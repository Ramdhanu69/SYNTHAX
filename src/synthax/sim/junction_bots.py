"""Extra junction bots driven by something other than the scripted traffic rule.

``DrivenBot`` drives an extra bot (``add_extra_bots``) along its route with its driver:

- ``path``: the ``PathFollower`` at the route's speed (it stops for what its rays see);
- ``blank``: the do-nothing command until something sets ``policy`` (a learner, later);
- ``model:<id>``: ``policy``, which the session sets to the model's driver, is called with
  ``bot_observation``: the junction observation from the bot's own seat.

Arriving at the route's end despawns the bot, like the scripted bots. A ``ModelError``
from the policy stops the bot (``error`` keeps the message). ``bot_observation`` gives
the layout of ``JunctionEnv._observation`` without sensor noise or dropout; called for
the ego at nominal parameters it equals the ego's observation (tested).
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np

from synthax.env import EnvConfig
from synthax.models.adapter import ModelError
from synthax.oracle.policy import _wrap
from synthax.scene.schema import ActorSpec

from .actors.base import Actor, WorldView
from .actors.traffic import REACH, Track
from .car_env import CLEARANCE_RANGE
from .junction_env import CROSS_TRACK_SCALE, INTENTS, MAX_YAW_RATE, N_TRACKS, REL_SPEED_SCALE, ROUTE_WINDOW
from .path_follower import PathFollower
from .scene_world import EGO
from .vehicles.car import MAX_STEER, TOP_SPEED


def bot_observation(
    view: WorldView,
    vid: str,
    perception: str,
    config: EnvConfig,
    track: Track,
    progress: float,
    intent: str,
    prev_action: np.ndarray,
) -> np.ndarray:
    """The ``JunctionEnv`` observation of vehicle ``vid`` on ``track`` at ``progress`` (no noise)."""
    pose = view.pose(vid)
    rx, ry, heading = track.at(progress)
    cross = -(pose.x - rx) * math.sin(heading) + (pose.y - ry) * math.cos(heading)
    speed, yaw_rate = view.velocity(vid)
    parts: list[Any] = []
    if "lidar" in perception:
        parts.append(view.raycast(vid, config.lidar_beams, config.lidar_range)[0] / config.lidar_range)
    parts += [
        [cross / CROSS_TRACK_SCALE, _wrap(heading - pose.yaw) / math.pi, 1.0 - progress / track.length],
        [float(intent == name) for name in INTENTS],
        [speed / TOP_SPEED, yaw_rate / MAX_YAW_RATE, view.steering(vid) / MAX_STEER],
        prev_action,
    ]
    if "tracks" in perception:
        parts.append(_tracks(view, vid))
    return np.clip(np.concatenate(parts), -1.0, 1.0).astype(np.float32)


def _tracks(view: WorldView, vid: str) -> np.ndarray:
    pose = view.pose(vid)
    cos_y, sin_y = math.cos(pose.yaw), math.sin(pose.yaw)
    own_v = view.linear_velocity(vid)
    found = []
    for other_id in [EGO] + [a.id for a in view.scene.actors]:
        if other_id == vid:
            continue
        other = view.pose(other_id)
        dx, dy = other.x - pose.x, other.y - pose.y
        distance = math.hypot(dx, dy)
        if distance > CLEARANCE_RANGE:  # despawned bodies are parked far away
            continue
        v = view.linear_velocity(other_id)
        dvx, dvy = v[0] - own_v[0], v[1] - own_v[1]
        found.append((distance, dx * cos_y + dy * sin_y, -dx * sin_y + dy * cos_y, dvx * cos_y + dvy * sin_y, -dvx * sin_y + dvy * cos_y))
    found.sort()
    out = np.zeros((N_TRACKS, 4))
    for row, (_, x, y, vx, vy) in enumerate(found[:N_TRACKS]):
        out[row] = (x / CLEARANCE_RANGE, y / CLEARANCE_RANGE, vx / REL_SPEED_SCALE, vy / REL_SPEED_SCALE)
    return out.ravel()


class DrivenBot(Actor):
    """An extra junction bot with a driver (see the module docstring)."""

    behavior_type = "waypoints"  # built by CarSceneEnv, not the actor registry

    def __init__(self, config: EnvConfig, driver: str, perception: str = "lidar+tracks") -> None:
        super().__init__(config)
        self.driver = driver
        self.perception = perception
        self.policy: Callable[[np.ndarray], Any] | None = None
        self.error: str | None = None

    def reset(self, spec: ActorSpec, rng: np.random.Generator) -> None:
        super().reset(spec, rng)
        b = spec.behavior
        self.track = Track(b.points)
        self.progress, _ = self.track.project(spec.pose[0], spec.pose[1], 0.0, ROUTE_WINDOW)
        self.prev_action = np.zeros(2, dtype=np.float32)
        self.follower = PathFollower(b.points, b.speed, self.config.control_hz) if self.driver == "path" else None
        self.finished = False

    def act(self, view: WorldView) -> tuple[float, float]:
        if self.finished:
            return 0.0, 0.0
        pose = view.pose(self.id)
        self.progress, _ = self.track.project(pose.x, pose.y, self.progress, self.progress + ROUTE_WINDOW)
        if self.progress >= self.track.length - REACH:
            self.finished = self.despawned = True
            return 0.0, 0.0
        if self.follower is not None:
            return self.follower.drive(view, self.id)
        if self.policy is None:
            return 0.0, 0.0
        intent = view.scene.metadata["bots"][self.id]["turn"]
        obs = bot_observation(view, self.id, self.perception, self.config, self.track, self.progress, intent, self.prev_action)
        try:
            action = np.clip(np.asarray(self.policy(obs), dtype=np.float32).reshape(-1)[:2], -1.0, 1.0)
        except ModelError as e:
            self.error, self.policy = str(e), None
            return 0.0, 0.0
        self.prev_action = action
        return float(action[0]), float(action[1])

    @property
    def status(self) -> str:
        """What the bot is doing, in plain words."""
        if self.error:
            return f"model error: {self.error}"
        if self.follower is not None:
            return self.follower.status
        if self.policy is None:
            return "waiting for a driver" if self.driver == "blank" else "stopped"
        return "driving"
