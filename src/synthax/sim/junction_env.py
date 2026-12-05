"""``JunctionEnv`` (``Synthax-Junction-v0``): drive a car through a seeded junction among traffic.

The level seed fixes the junction, the ego's intent and the traffic
(``generate_junction(level_seed, traffic_level)``); the environment seed fixes the
physical parameters, sensor noise and hidden effects through ``SceneEnv``'s streams.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pybullet as p
from gymnasium import spaces

from synthax.env import EnvConfig
from synthax.oracle.policy import _wrap
from synthax.scene.scenarios import JunctionConfig
from synthax.sensors import corrupt_lidar

from .actors.traffic import Track
from .car_env import CLEARANCE_RANGE, CarSceneEnv, JunctionSource, junction_config
from .scene_world import EGO
from .vehicles.car import MAX_STEER, TOP_SPEED, WHEELBASE

INTENTS = ("straight", "left", "right")
PERCEPTIONS = ("lidar", "tracks", "lidar+tracks")
N_TRACKS = 3
CROSS_TRACK_SCALE = 1.0  # m
MAX_YAW_RATE = TOP_SPEED * math.tan(MAX_STEER) / WHEELBASE  # rad/s at top speed and full steer
REL_SPEED_SCALE = 3.0  # m/s: above the ego's top speed plus the fastest bot (1.17 m/s)
ROUTE_WINDOW = 1.0  # m of route searched ahead of the last projection


class JunctionEnv(CarSceneEnv):
    """Reach the exit of the junction through traffic, without touching anything.

    **Options**: ``traffic_level`` 0 to 3, or a tuple of levels chosen per episode by
    ``level_seed % len(levels)``; ``drive_side`` ``"left"`` or ``"right"``; ``perception``
    ``"lidar"``, ``"tracks"`` or ``"lidar+tracks"``; ``config`` an ``EnvConfig``
    (``randomization``, ``hidden_effects``; default ``junction_config()``, 40 s);
    ``extra_bots`` one driver name per extra bot (``add_extra_bots``, ``junction_bots``).

    **Action** ``Box(-1, 1, (2,))``: ``(steer, throttle)`` of the car.

    **Observation** flat float32, every value in [-1, 1]; blocks in this order, the LiDAR
    block only with ``lidar`` and the track block only with ``tracks`` perception:

    ===================== ===== =====================================================
    Block                 Size  Value
    ===================== ===== =====================================================
    LiDAR                 16    range / 6 m, in [0, 1] (noise and dropout applied)
    cross-track error     1     signed distance left of the route / 1 m, clipped
    heading error         1     (route heading - ego yaw) / pi, wrapped
    route left            1     fraction of the route length still ahead, in [0, 1]
    intent                3     one-hot (straight, left, right)
    speed                 1     forward speed / 1.5 m/s
    yaw rate              1     yaw rate / 2.89 rad/s (top speed at full steer)
    steering              1     steering angle / 30 degrees
    previous action       2     (steer, throttle)
    tracks                3x4   the 3 nearest actors within 6 m by centre distance,
                                nearest first: relative (x, y) / 6 m and relative
                                (vx, vy) / 3 m/s in the ego frame; zero padded
    ===================== ===== =====================================================

    Tracks are privileged detected objects. Each is missed with the LiDAR dropout
    probability, and its position gets Gaussian noise with the LiDAR noise std (m).

    **Reward** per step: route progress (m, along the ego route) - 0.01, -10 on
    collision, +10 on success (``EnvConfig`` weights). **Episode end**: success (goal,
    radius 0.4 m, reached without contact), collision with anything (terminated), or
    the timeout (truncated). **info**: ``SceneEnv``'s keys plus ``traffic_level``,
    ``intent`` and ``min_clearance`` (m, closest points, smallest so far).
    """

    def __init__(
        self,
        traffic_level: int | tuple[int, ...] = (0, 1, 2),
        drive_side: str = "left",
        perception: str = "lidar+tracks",
        config: EnvConfig | None = None,
        extra_bots: tuple[str, ...] = (),
    ) -> None:
        if perception not in PERCEPTIONS:
            raise ValueError(f"perception must be one of {PERCEPTIONS}, got {perception!r}")
        levels = (traffic_level,) if isinstance(traffic_level, int) else tuple(traffic_level)
        if not levels or any(level not in (0, 1, 2, 3) for level in levels):
            raise ValueError(f"traffic levels must be 0 to 3, got {traffic_level!r}")
        self.perception = perception
        self._route: Track | None = None
        self._progress = 0.0
        super().__init__(JunctionSource(levels, JunctionConfig(drive_side=drive_side), extra_bots), config or junction_config())

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        self._route = None  # rebuilt from the new scene by the first observation
        return super().reset(seed=seed, options=options)

    # ------------------------------------------------------------------ route

    def _route_track(self) -> Track:
        if self._route is None:
            self._route = Track(next(path for path in self.scene.paths if path.id == "ego_route").points)
            pose = self.world.pose(EGO)
            self._progress, _ = self._route.project(pose.x, pose.y, 0.0, ROUTE_WINDOW)
        return self._route

    def _advance(self) -> float:
        """Move the route projection forward; return the progress (m) since the last call."""
        track = self._route_track()
        pose = self.world.pose(EGO)
        s, _ = track.project(pose.x, pose.y, self._progress, self._progress + ROUTE_WINDOW)
        progress, self._progress = s - self._progress, s
        return progress

    # --------------------------------------------------------- overrides

    def _observation_space(self) -> spaces.Box:
        lidar = self.config.lidar_beams if "lidar" in self.perception else 0
        tracks = 4 * N_TRACKS if "tracks" in self.perception else 0
        n = lidar + 3 + 3 + 3 + self._action_dim + tracks
        return spaces.Box(-np.ones(n, dtype=np.float32), np.ones(n, dtype=np.float32), dtype=np.float32)

    def _reward(self, distance: float, success: bool, collided: bool) -> float:
        c = self.config
        return (
            c.progress_weight * self._advance()
            - c.time_penalty
            - (c.collision_penalty if collided else 0.0)
            + (c.goal_bonus if success else 0.0)
        )

    def _observation(self) -> np.ndarray:
        c = self.config
        track = self._route_track()
        pose = self.world.pose(EGO)
        rx, ry, heading = track.at(self._progress)
        cross = -(pose.x - rx) * math.sin(heading) + (pose.y - ry) * math.cos(heading)
        speed, yaw_rate = self.world.velocity(EGO)
        intent = self.scene.metadata["intent"]
        parts = []
        if "lidar" in self.perception:
            lidar = self.world.raycast(EGO, c.lidar_beams, c.lidar_range)[0]
            q = self._params
            parts.append(corrupt_lidar(lidar, c.lidar_range, q.lidar_noise_std, q.lidar_dropout, self._noise_rng) / c.lidar_range)
        parts += [
            [cross / CROSS_TRACK_SCALE, _wrap(heading - pose.yaw) / math.pi, 1.0 - self._progress / track.length],
            [float(intent == name) for name in INTENTS],
            [speed / TOP_SPEED, yaw_rate / MAX_YAW_RATE, self.world.ego.steering / MAX_STEER],
            self._prev_action,
        ]
        if "tracks" in self.perception:
            parts.append(self._tracks())
        return np.clip(np.concatenate(parts), -1.0, 1.0).astype(np.float32)

    def _tracks(self) -> np.ndarray:
        """The ``N_TRACKS`` nearest active actors within range, in the ego frame (see the class docstring)."""
        cid = self.world.client_id
        pose = self.world.pose(EGO)
        cos_y, sin_y = math.cos(pose.yaw), math.sin(pose.yaw)
        ego_v = p.getBaseVelocity(self.world.ego.body, physicsClientId=cid)[0]
        found = []
        for vid, vehicle in self.world.vehicles.items():
            if vid == EGO or vid in self.world.despawned:
                continue
            other = vehicle.pose()
            dx, dy = other.x - pose.x, other.y - pose.y
            distance = math.hypot(dx, dy)
            if distance > CLEARANCE_RANGE:
                continue
            v = p.getBaseVelocity(vehicle.body, physicsClientId=cid)[0]
            dvx, dvy = v[0] - ego_v[0], v[1] - ego_v[1]
            found.append(
                (distance, dx * cos_y + dy * sin_y, -dx * sin_y + dy * cos_y, dvx * cos_y + dvy * sin_y, -dvx * sin_y + dvy * cos_y)
            )
        found.sort()
        out = np.zeros((N_TRACKS, 4))
        q, rng, row = self._params, self._noise_rng, 0
        for _, x, y, vx, vy in found:
            if row == N_TRACKS:
                break
            if q.lidar_dropout > 0.0 and rng.random() < q.lidar_dropout:
                continue
            if q.lidar_noise_std > 0.0:
                x, y = x + rng.normal(0.0, q.lidar_noise_std), y + rng.normal(0.0, q.lidar_noise_std)
            out[row] = (x / CLEARANCE_RANGE, y / CLEARANCE_RANGE, vx / REL_SPEED_SCALE, vy / REL_SPEED_SCALE)
            row += 1
        return out.ravel()

    def _info(self, success: bool, collided_with: str | None) -> dict[str, Any]:
        info = super()._info(success, collided_with)
        info["traffic_level"] = self.scene.metadata["traffic_level"]
        info["intent"] = self.scene.metadata["intent"]
        return info
