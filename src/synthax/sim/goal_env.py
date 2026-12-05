"""``GoalEnv`` (``Synthax-Goal-v0``): a car that knows only where its goal is, and its scene sources.

The agent is given no route, no path errors and no speed or braking input: only range
finders, the goal's direction and distance, its own motion and its previous action. Its
controls are steer and throttle. It must find its own way to the goal by trial.

``CustomSource`` and ``JunctionGoalSource`` let a curriculum stage (``synthax.train.curriculum``)
change the scene; the stage reaches them through ``reset(options={"stage": ...})``.
"""

from __future__ import annotations

import copy
import math
from typing import Any

import numpy as np
from gymnasium import spaces

from synthax.env import EnvConfig
from synthax.scene import scene_hash
from synthax.scene.custom import CustomError, build_scene
from synthax.scene.scenarios import JunctionConfig, generate_junction
from synthax.scene.scenarios.junction import add_extra_bots
from synthax.sensors import corrupt_lidar

from .car_env import CarSceneEnv, JunctionSource
from .junction_env import MAX_YAW_RATE, N_TRACKS, JunctionEnv
from .scene_env import as_scene_source
from .scene_world import EGO
from .vehicles.car import MAX_STEER, TOP_SPEED

GOAL_SCALE = 5.0  # m: a goal distance d is observed as tanh(d / GOAL_SCALE), so any map size fits [0, 1]
TIMEOUT_BASE = 10.0  # s
TIMEOUT_PER_METRE = 3.0  # s per metre of straight-line start-to-goal distance
MAX_REDRAWS = 20  # jitter draws tried before a source falls back to the unjittered map
FULL_STAGE = {"name": "full", "goal_distance": None, "obstacles": 1.0, "jitter": True}


class CustomSource:
    """Scene source for a custom map document (``synthax.scene.custom``).

    Each level seed gives the document's scene with seeded jitter: the start moves by up
    to ``jitter`` m in x and y and turns by up to ``jitter`` rad, and every obstacle moves
    by up to ``jitter`` m in x and y. Every scene is checked like the document itself
    (``build_scene``, reachability included); a draw that fails is drawn again, up to
    ``MAX_REDRAWS`` times, then the unjittered map is used. ``jitter = 0`` gives the exact
    map. ``map_hash`` is the canonical hash of the unjittered scene.

    ``stage`` (None, or a curriculum stage of kind ``custom``) changes the scene: the goal
    is moved toward the start to ``goal_distance`` m (None keeps it), a seeded fraction
    ``obstacles`` of the obstacles is kept in document order, and the jitter is applied only
    when ``jitter`` is true. None means the full map with jitter.
    """

    def __init__(self, document: dict[str, Any], jitter: float = 0.0) -> None:
        if jitter < 0.0:
            raise ValueError(f"jitter must be at least 0, got {jitter}")
        self.document = copy.deepcopy(document)
        self.base = build_scene(self.document)
        self.map_hash = scene_hash(self.base)
        self.jitter = float(jitter)
        self.stage: dict[str, Any] | None = None

    def scene(self, level_seed: int):  # type: ignore[no-untyped-def]
        stage = self.stage or FULL_STAGE
        rng = np.random.default_rng(level_seed)
        doc = copy.deepcopy(self.document)
        n = len(doc.get("obstacles", []))
        keep = round(n * stage["obstacles"])
        if keep < n:
            chosen = sorted(int(i) for i in rng.permutation(n)[:keep])
            doc["obstacles"] = [doc["obstacles"][i] for i in chosen]
        if stage["goal_distance"] is not None:
            (sx, sy), (gx, gy) = doc["start"][:2], doc["goal"]
            d = math.hypot(gx - sx, gy - sy)
            if stage["goal_distance"] < d:
                f = stage["goal_distance"] / d
                doc["goal"] = [sx + f * (gx - sx), sy + f * (gy - sy)]
        if stage["jitter"] and self.jitter > 0.0:
            for _ in range(MAX_REDRAWS):
                try:
                    return build_scene(self._jittered(doc, rng))
                except CustomError:
                    continue
        return self.base if doc == self.document else build_scene(doc)

    def _jittered(self, doc: dict[str, Any], rng: np.random.Generator) -> dict[str, Any]:
        j = self.jitter
        out = copy.deepcopy(doc)
        x, y, yaw = out["start"]
        dx, dy, dyaw = rng.uniform(-j, j, 3)
        out["start"] = [x + dx, y + dy, yaw + dyaw]
        for o in out.get("obstacles", []):
            ox, oy = rng.uniform(-j, j, 2)
            o["x"], o["y"] = o["x"] + ox, o["y"] + oy
        return out


class JunctionGoalSource(JunctionSource):
    """``JunctionSource`` whose ``stage`` (None, or a curriculum stage of kind ``junction``) sets
    the traffic level of every scene; None cycles ``traffic_level`` by level seed as before."""

    def __init__(
        self, traffic_level: int | tuple[int, ...] = (0, 1, 2, 3), config: JunctionConfig | None = None,
        extra_bots: tuple[str, ...] = (),
    ) -> None:
        super().__init__(traffic_level, config, extra_bots)
        self.stage: dict[str, Any] | None = None

    def scene(self, level_seed: int):  # type: ignore[no-untyped-def]
        if self.stage is None:
            return super().scene(level_seed)
        return add_extra_bots(generate_junction(level_seed, self.stage["traffic_level"], self.config), self.extra_bots)


class GoalEnv(CarSceneEnv):
    """Drive a car to the goal of any car scene, knowing only where the goal is.

    **Arguments**: ``scene_source`` as ``SceneEnv`` (a ``CustomSource``, a ``JunctionGoalSource``,
    a scene, a path ...); ``config`` an ``EnvConfig`` (weights, sensing, randomization; its
    episode length is not used); ``tracks`` adds the nearest-actor block (None: when the
    scene of level seed 0 has actors).

    **Action** ``Box(-1, 1, (2,))``: ``(steer, throttle)``.

    **Observation** float32, every value in [-1, 1]; 24 values, 36 with tracks:

    =============== ===== ===========================================================
    Block           Size  Value
    =============== ===== ===========================================================
    LiDAR           16    range / 6 m, noise and dropout as ``JunctionEnv``
    goal bearing    2     sin, cos of the goal's bearing in the ego frame
    goal distance   1     tanh(straight-line distance / 5 m)
    speed           1     forward speed / 1.5 m/s
    yaw rate        1     yaw rate / 2.89 rad/s
    steering        1     steering angle / 30 degrees
    previous action 2     (steer, throttle)
    tracks          3x4   with ``tracks``: as ``JunctionEnv``
    =============== ===== ===========================================================

    The scene's paths (``ego_route``) and route metadata are never read.

    **Reward** ``SceneEnv``'s: decrease of the straight-line goal distance - 0.01, -10 on
    collision, +10 on success (``EnvConfig`` weights). **Episode end**: success, contact
    with anything (map boundary included), or the timeout of
    ``TIMEOUT_BASE + TIMEOUT_PER_METRE * start-to-goal distance`` seconds (truncated).

    **Options**: ``SceneEnv``'s, and ``stage``: a curriculum stage (or None) for the scene
    source, kept for later resets until another is given. **info** adds ``stage`` (its
    name, or None) and ``max_steps``.
    """

    def __init__(self, scene_source: Any, config: EnvConfig | None = None, tracks: bool | None = None) -> None:
        source = as_scene_source(scene_source)
        self.tracks = bool(source.scene(0).actors) if tracks is None else bool(tracks)
        self._max_steps = 0
        super().__init__(source, config)

    # Same nearest-actor block, noise and draw order as JunctionEnv.
    _tracks = JunctionEnv._tracks

    def set_stage(self, stage: dict[str, Any] | None) -> None:
        """Use ``stage`` from the next reset on."""
        if not hasattr(self.source, "stage"):
            raise ValueError("this scene source has no curriculum stages")
        self.source.stage = stage

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        if options and "stage" in options:
            self.set_stage(options["stage"])
        obs, info = super().reset(seed=seed, options=options)
        self._max_steps = math.ceil((TIMEOUT_BASE + TIMEOUT_PER_METRE * self._prev_distance) * self.config.control_hz)
        info["max_steps"] = self._max_steps
        return obs, info

    def _observation_space(self) -> spaces.Box:
        n = self.config.lidar_beams + 3 + 3 + self._action_dim + (4 * N_TRACKS if self.tracks else 0)
        return spaces.Box(-np.ones(n, dtype=np.float32), np.ones(n, dtype=np.float32), dtype=np.float32)

    def _episode_end(self, success: bool, collided: bool) -> tuple[bool, bool]:
        terminated = success or collided
        return terminated, not terminated and self._steps >= self._max_steps

    def _observation(self) -> np.ndarray:
        c, q = self.config, self._params
        pose = self.world.pose(EGO)
        gx, gy = self.scene.ego.goal.position
        bearing = math.atan2(gy - pose.y, gx - pose.x) - pose.yaw
        speed, yaw_rate = self.world.velocity(EGO)
        lidar = self.world.raycast(EGO, c.lidar_beams, c.lidar_range)[0]
        parts = [
            corrupt_lidar(lidar, c.lidar_range, q.lidar_noise_std, q.lidar_dropout, self._noise_rng) / c.lidar_range,
            [math.sin(bearing), math.cos(bearing), math.tanh(self._goal_distance() / GOAL_SCALE)],
            [speed / TOP_SPEED, yaw_rate / MAX_YAW_RATE, self.world.ego.steering / MAX_STEER],
            self._prev_action,
        ]
        if self.tracks:
            parts.append(self._tracks())
        return np.clip(np.concatenate(parts), -1.0, 1.0).astype(np.float32)

    def _info(self, success: bool, collided_with: str | None) -> dict[str, Any]:
        info = super()._info(success, collided_with)
        stage = getattr(self.source, "stage", None)
        info["stage"] = None if stage is None else stage["name"]
        info["max_steps"] = self._max_steps
        return info
