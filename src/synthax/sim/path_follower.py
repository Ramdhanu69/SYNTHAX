"""``PathFollower``: drive a car along any polyline route at a target speed.

Steering is pure pursuit on the densified route (``Track``, ``pursuit_steer``). The wanted
speed is the target speed, lowered for bends (lateral acceleration at most
``LATERAL_ACCEL``), for the end of the route and for obstacles: the car's own forward fan
of range rays (``SCAN_BEAMS`` over ``SCAN_FOV``, ``SCAN_RANGE`` long) finds hit points;
a hit within ``CORRIDOR`` of the route ahead limits the speed so the car can stop with
its front bumper ``STOP_GAP`` short of it. ``SpeedController`` turns the wanted speed
into throttle. No randomness: the same poses and ranges give the same commands.

``status`` says in plain words what it is doing: ``following the route``, ``slowing for
a bend``, ``slowing for an obstacle ahead``, ``stopped, the route is blocked`` or
``arrived``.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .actors.traffic import SpeedController, Track, pursuit_steer
from .scene_world import EGO
from .vehicles.car import HALF_EXTENTS, TOP_SPEED

CRUISE = 0.8  # m/s, default target speed
LATERAL_ACCEL = 1.5  # m/s^2
STOP_DECEL = 1.5  # m/s^2, for obstacles and the route end
STOP_GAP = 0.25  # m between the front bumper and an obstacle when stopped
CORRIDOR = HALF_EXTENTS[1] + 0.1  # m: a hit this close to the route is in the way
REACH = 0.15  # m before the route end counts as arrived
STOPPED = 0.05  # m/s: a wanted speed below this is a stop
SCAN_BEAMS = 15
SCAN_FOV = math.radians(90.0)
SCAN_RANGE = 3.0  # m from the car's centre
SCAN_ANGLES = np.linspace(-SCAN_FOV / 2.0, SCAN_FOV / 2.0, SCAN_BEAMS)  # rad from the heading, as SceneWorld.raycast
WINDOW = 1.0  # m of route searched ahead of the last progress for the car's place


class PathFollower:
    """Follow ``route`` (two or more (x, y) points) at ``speed`` m/s; see the module docstring."""

    def __init__(self, route: Any, speed: float = CRUISE, control_hz: float = 30.0) -> None:
        points = np.asarray(route, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
            raise ValueError("route: expected two or more (x, y) points")
        if not np.isfinite(points).all():
            raise ValueError("route: points must be finite")
        if not 0.0 < speed <= TOP_SPEED:
            raise ValueError(f"speed must be in (0, {TOP_SPEED}] m/s")
        self.track = Track(points)
        self.speed = float(speed)
        self.control_hz = control_hz
        self.reset()

    def reset(self) -> None:
        self.progress: float | None = None
        self.status = "following the route"
        self._speed = SpeedController(self.control_hz)

    def command(self, x: float, y: float, yaw: float, distances: np.ndarray, angles: np.ndarray) -> tuple[float, float]:
        """Normalized ``(steer, throttle)`` from the car's pose and its range rays.

        ``distances`` (m from the car's centre; ``inf`` or beyond ``SCAN_RANGE`` for no hit)
        and ``angles`` (rad from the heading) describe the rays.
        """
        track = self.track
        if self.progress is None:
            self.progress, _ = track.project(x, y)
        else:
            self.progress, _ = track.project(x, y, self.progress, self.progress + WINDOW)
        left = track.length - self.progress
        if left <= REACH:
            self.status = "arrived"
            return 0.0, self._speed.throttle(0.0)

        steer, curvature = pursuit_steer(track, self.progress, x, y, yaw)
        bend = math.sqrt(LATERAL_ACCEL / max(abs(curvature), 1e-6))
        end = math.sqrt(2.0 * STOP_DECEL * left)
        free = self.free_distance(x, y, yaw, distances, angles)
        block = math.sqrt(2.0 * STOP_DECEL * max(0.0, free - STOP_GAP))
        speed = min(self.speed, bend, end, block)
        if block <= speed and block < self.speed:
            self.status = "stopped, the route is blocked" if block < STOPPED else "slowing for an obstacle ahead"
        elif bend < self.speed and bend <= end:
            self.status = "slowing for a bend"
        else:
            self.status = "following the route"
        return steer, self._speed.throttle(speed)

    def free_distance(self, x: float, y: float, yaw: float, distances: np.ndarray, angles: np.ndarray) -> float:
        """Route length (m) from the front bumper to the nearest ray hit on the route ahead."""
        d = np.asarray(distances, dtype=float)
        a = np.asarray(angles, dtype=float)
        seen = d < SCAN_RANGE
        best = math.inf
        s0 = self.progress or 0.0
        for dist, angle in zip(d[seen].tolist(), a[seen].tolist()):
            hx, hy = x + dist * math.cos(yaw + angle), y + dist * math.sin(yaw + angle)
            s, lateral = self.track.project(hx, hy, s0, s0 + SCAN_RANGE + WINDOW)
            if lateral <= CORRIDOR and s > s0:
                best = min(best, s - s0 - HALF_EXTENTS[0])
        return best

    def drive(self, world: Any, vid: str) -> tuple[float, float]:
        """The command for vehicle ``vid`` of a ``SceneWorld`` or ``WorldView``: its pose and own scan."""
        pose = world.pose(vid)
        distances, hits = world.raycast(vid, SCAN_BEAMS, SCAN_RANGE, SCAN_FOV)
        return self.command(pose.x, pose.y, pose.yaw, np.where(hits >= 0, distances, math.inf), SCAN_ANGLES)


class EgoPathFollower:
    """A driver: ``PathFollower`` for the car ego of a ``CarSceneEnv`` on the scene's ``ego_route``.

    Call it with an observation (ignored; it reads the ego's pose and scans with its rays).
    """

    def __init__(self, env: Any, speed: float = CRUISE) -> None:
        self.env = env.unwrapped
        if self.env._ego_type != "car":
            raise ValueError("path follower: the ego must be a car")
        route = next((path for path in self.env.scene.paths if path.id == "ego_route"), None)
        if route is None:
            raise ValueError("path follower: the scene needs a path with id 'ego_route'")
        self.follower = PathFollower(route.points, speed, self.env.config.control_hz)

    @property
    def status(self) -> str:
        return self.follower.status

    def __call__(self, observation: np.ndarray | None = None) -> np.ndarray:
        return np.array(self.follower.drive(self.env.world, EGO), dtype=np.float32)
