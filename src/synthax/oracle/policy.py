"""Scripted oracle: A* route on the shared grid, followed by pure pursuit.

The oracle reads privileged state (the level and the true pose) from the
environment, but acts only through ``env.step``, so it drives the same
force-based physics as a learned agent.
"""

from __future__ import annotations

import math

import gymnasium as gym
import numpy as np

from ..engine.grid import GRID_RESOLUTION, ROBOT_RADIUS, cell_to_world, find_path, occupancy_grid, world_to_cell
from ..engine.levels import Level

# Wall inflations tried in order. Wider ones keep the route away from walls;
# the last equals the generator's, so a route exists whenever the level is solvable.
INFLATIONS = (ROBOT_RADIUS + 0.25, ROBOT_RADIUS + 0.15, ROBOT_RADIUS + 0.05)
WAYPOINT_SPACING = 0.05  # m, between points of the followed path


def plan_path(level: Level) -> np.ndarray | None:
    """Smoothed route from start to goal as an ``(n, 2)`` array of points, or None."""
    start = (level.start.x, level.start.y)
    for inflation in INFLATIONS:
        blocked = occupancy_grid(level, inflation=inflation)
        cells = find_path(
            blocked,
            world_to_cell(*start, level.arena_size),
            world_to_cell(*level.goal, level.arena_size),
        )
        if cells is not None:
            points = [start] + [cell_to_world(c, level.arena_size) for c in cells[1:-1]] + [level.goal]
            return _densify(_shortcut(points, blocked, level.arena_size))
    return None


def _shortcut(points: list[tuple[float, float]], blocked: np.ndarray, arena_size: float) -> list[tuple[float, float]]:
    """Greedy line-of-sight smoothing: jump to the farthest point visible on the grid."""
    smoothed = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not _visible(points[i], points[j], blocked, arena_size):
            j -= 1
        smoothed.append(points[j])
        i = j
    return smoothed


def _visible(a: tuple[float, float], b: tuple[float, float], blocked: np.ndarray, arena_size: float) -> bool:
    n = max(1, math.ceil(math.dist(a, b) / (GRID_RESOLUTION / 2.0)))
    for t in np.linspace(0.0, 1.0, n + 1):
        if blocked[world_to_cell(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), arena_size)]:
            return False
    return True


def _densify(vertices: list[tuple[float, float]]) -> np.ndarray:
    points = [np.asarray(vertices[0])]
    for a, b in zip(vertices[:-1], vertices[1:]):
        a, b = np.asarray(a), np.asarray(b)
        n = max(1, math.ceil(np.linalg.norm(b - a) / WAYPOINT_SPACING))
        points.extend(a + (b - a) * k / n for k in range(1, n + 1))
    return np.array(points)


class OraclePolicy:
    """Pure-pursuit path follower with privileged access to the level and true pose.

    Call it with an observation (ignored) to get a normalized ``(left, right)``
    wheel action. It replans whenever the environment loads a new level. If no
    route exists it returns zeros, and ``path`` is None.
    """

    def __init__(self, env: gym.Env, lookahead: float = 0.6, slowdown: float = 0.5) -> None:
        self.env = env.unwrapped
        self.lookahead = lookahead  # m
        self.slowdown = slowdown  # speed is divided by 1 + slowdown * |curvature in 1/m|
        self.path: np.ndarray | None = None
        self._level: Level | None = None
        self._progress = 0  # index of the path point the robot has reached

    def __call__(self, observation: np.ndarray | None = None) -> np.ndarray:
        env = self.env
        if env.level is not self._level:
            self._level = env.level
            self.path = plan_path(env.level)
            self._progress = 0
        if self.path is None:
            return np.zeros(2, dtype=np.float32)

        pose = env.world.robot_pose()
        position = np.array([pose.x, pose.y])
        distances = np.linalg.norm(self.path - position, axis=1)
        window = distances[self._progress : self._progress + round(1.0 / WAYPOINT_SPACING)]
        self._progress += int(np.argmin(window))
        ahead = np.nonzero(distances[self._progress :] >= self.lookahead)[0]
        target = self.path[self._progress + ahead[0]] if len(ahead) else self.path[-1]

        c = env.config
        alpha = _wrap(math.atan2(target[1] - pose.y, target[0] - pose.x) - pose.yaw)
        if abs(alpha) > math.pi / 2.0:  # target behind: turn on the spot
            speed, yaw_rate = 0.0, math.copysign(c.max_yaw_rate / 2.0, alpha)
        else:
            curvature = 2.0 * math.sin(alpha) / max(float(np.linalg.norm(target - position)), 1e-6)
            speed = c.max_speed / (1.0 + self.slowdown * abs(curvature))
            yaw_rate = speed * curvature

        half_track = c.track_width / 2.0
        wheels = np.array([speed - yaw_rate * half_track, speed + yaw_rate * half_track]) / (
            c.wheel_radius * c.max_wheel_speed
        )
        wheels /= max(1.0, float(np.max(np.abs(wheels))))  # keep the curvature when saturating
        return wheels.astype(np.float32)


def _wrap(angle: float) -> float:
    return (angle + math.pi) % (2.0 * math.pi) - math.pi
