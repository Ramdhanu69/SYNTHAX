"""``DroneEnv`` (``Synthax-Drone-v0``): fly a quadcopter to a goal through a drone scene, goal-only.

The observation never holds a route or planned path. 33 values in [-1, 1]:

| Block | Size | Scaling |
| --- | --- | --- |
| range rays: 16 level around the heading, up, down, forward 45 deg up and down | 20 | / ``RAY_RANGE`` |
| goal direction, unit vector in the body frame | 3 | none |
| straight-line goal distance | 1 | tanh(d / 5 m) |
| velocity in the body frame | 3 | / 3 m/s, clipped |
| roll, pitch | 2 | / (pi / 2), clipped |
| previous action | 4 | none |

Action: the world's normalised (thrust, roll rate, pitch rate, yaw rate). Reward: progress toward the goal (m)
- 0.01 per step - 10 on a crash + 10 on reaching the goal. A crash or the goal terminates; the episode is
truncated after ``TIMEOUT_BASE + TIMEOUT_PER_METRE * start-to-goal distance`` seconds.

Reset options: ``level_seed`` and ``stage`` (a drone curriculum stage or None, for a source with
``set_stage`` such as ``synthax.drone.stages.DroneGoalSource``; kept until changed). ``info["stage"]`` is
the stage's name or None.
"""

from __future__ import annotations

import math
from typing import Any

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .scenes import DroneScene, make_scene, scene_hash
from .world import CONTROL_HZ, DroneWorld

RAY_RANGE = 5.0  # m
GOAL_SCALE = 5.0  # m
SPEED_SCALE = 3.0  # m/s
TIMEOUT_BASE = 10.0  # s
TIMEOUT_PER_METRE = 2.0  # s
TIME_PENALTY = 0.01
CRASH_PENALTY = 10.0
GOAL_BONUS = 10.0


def _ray_directions() -> np.ndarray:
    level = [(math.cos(a), math.sin(a), 0.0) for a in np.arange(16) * (2.0 * math.pi / 16)]
    d = 1.0 / math.sqrt(2.0)
    return np.array(level + [(0.0, 0.0, 1.0), (0.0, 0.0, -1.0), (d, 0.0, d), (d, 0.0, -d)])


RAYS = _ray_directions()  # in the heading frame: yaw only, so the fan stays level when the drone tilts
OBS_SIZE = len(RAYS) + 3 + 1 + 3 + 2 + 4


class _Named:
    def __init__(self, name: str) -> None:
        make_scene(name, 0)  # fail early on an unknown name
        self.name = name

    def scene(self, level_seed: int) -> DroneScene:
        return make_scene(self.name, level_seed)


class _Fixed:
    def __init__(self, scene: DroneScene) -> None:
        self.fixed = scene

    def scene(self, level_seed: int) -> DroneScene:
        return self.fixed


class DroneEnv(gym.Env):
    """``scene``: a name from ``scenes.SCENES``, a ``DroneScene``, or any object with ``scene(level_seed)``."""

    metadata = {"render_modes": []}

    def __init__(self, scene: Any = "field_easy") -> None:
        if isinstance(scene, str):
            self.source = _Named(scene)
        elif isinstance(scene, DroneScene):
            self.source = _Fixed(scene)
        elif hasattr(scene, "scene"):
            self.source = scene
        else:
            raise TypeError("scene must be a scene name, a DroneScene or an object with scene(level_seed)")
        self.observation_space = spaces.Box(-1.0, 1.0, (OBS_SIZE,), dtype=np.float32)
        self.action_space = spaces.Box(-1.0, 1.0, (4,), dtype=np.float32)
        self.world = DroneWorld()
        self.scene: DroneScene | None = None
        self._hash = ""
        self.level_seed = 0
        self._prev_action = np.zeros(4)
        self._distance = 0.0
        self._steps = 0
        self.max_steps = 0

    def set_stage(self, stage: dict[str, Any] | None) -> None:
        """Use the curriculum ``stage`` from the next reset on (a source with stages only)."""
        if not hasattr(self.source, "set_stage"):
            raise ValueError("this scene source has no curriculum stages")
        self.source.set_stage(stage)

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        if options and "stage" in options:
            self.set_stage(options["stage"])
        if options and "level_seed" in options:
            self.level_seed = int(options["level_seed"])
        else:
            self.level_seed = int(self.np_random.integers(0, 2**31 - 1))
        self.scene = self.source.scene(self.level_seed)
        self._hash = scene_hash(self.scene)
        self.world.load(self.scene.size, self.scene.boxes, self.scene.start)
        self._prev_action = np.zeros(4)
        self._steps = 0
        self._distance = self._goal_distance()
        seconds = TIMEOUT_BASE + TIMEOUT_PER_METRE * self._distance
        self.max_steps = int(math.ceil(seconds * CONTROL_HZ))
        return self._observation(), self._info(False, None)

    def step(self, action: Any) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        if self.scene is None:
            raise RuntimeError("call reset() before step()")
        a = np.clip(np.nan_to_num(np.asarray(action, dtype=float).reshape(4)), -1.0, 1.0)
        self.world.step(a)
        self._prev_action = a
        self._steps += 1
        distance = self._goal_distance()
        crashed = self.world.collision()
        success = crashed is None and distance < self.scene.goal_radius
        reward = (self._distance - distance) - TIME_PENALTY
        reward += GOAL_BONUS if success else 0.0
        reward -= CRASH_PENALTY if crashed else 0.0
        self._distance = distance
        terminated = success or crashed is not None
        truncated = not terminated and self._steps >= self.max_steps
        return self._observation(), float(reward), terminated, truncated, self._info(success, crashed)

    def clearance(self) -> float:
        """Distance (m) from the drone's centre to the nearest obstacle box; inf without boxes."""
        if not self.scene.boxes:
            return math.inf
        boxes = self.scene.boxes
        lo = np.array([(b.center[0] - b.half[0], b.center[1] - b.half[1], b.z0) for b in boxes])
        hi = np.array([(b.center[0] + b.half[0], b.center[1] + b.half[1], b.z1) for b in boxes])
        position = np.asarray(self.world.state().position)
        gap = np.maximum(np.maximum(lo - position, position - hi), 0.0)
        return float(np.sqrt((gap * gap).sum(axis=1)).min())

    def _goal_distance(self) -> float:
        return float(np.linalg.norm(np.asarray(self.scene.goal) - np.asarray(self.world.state().position)))

    def _observation(self) -> np.ndarray:
        s = self.world.state()
        rot = s.rotation
        yaw = s.attitude[2]
        c, si = math.cos(yaw), math.sin(yaw)
        # Rotated elementwise: a 2-D matrix product crashes this machine's numpy BLAS.
        x, y = RAYS[:, 0], RAYS[:, 1]
        turned = np.stack([c * x - si * y, si * x + c * y, RAYS[:, 2]], axis=1)
        rays = self.world.raycast(turned, RAY_RANGE) / RAY_RANGE
        to_goal = np.asarray(self.scene.goal) - np.asarray(s.position)
        distance = float(np.linalg.norm(to_goal))
        direction = rot.T @ to_goal / max(distance, 1e-9)
        velocity = np.clip(rot.T @ np.asarray(s.velocity) / SPEED_SCALE, -1.0, 1.0)
        attitude = np.clip(np.asarray(s.attitude[:2]) / (math.pi / 2.0), -1.0, 1.0)
        obs = np.concatenate([rays, direction, [math.tanh(distance / GOAL_SCALE)], velocity, attitude, self._prev_action])
        return np.clip(obs, -1.0, 1.0).astype(np.float32)

    def _info(self, success: bool, crashed: str | None) -> dict[str, Any]:
        return {
            "level_seed": self.level_seed,
            "scene_hash": self._hash,
            "success": success,
            "collided": crashed is not None,
            "collided_with": crashed,
            "distance_to_goal": self._distance,
            "episode_steps": self._steps,
            "max_steps": self.max_steps,
            "stage": None if getattr(self.source, "stage", None) is None else self.source.stage["name"],
        }

    def close(self) -> None:
        self.world.close()
