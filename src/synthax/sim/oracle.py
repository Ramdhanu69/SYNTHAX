"""Scripted driver for scenes: the ``OraclePolicy`` route and pursuit on a scene's grid.

Planning uses ``synthax.scene.raster`` with the oracle's inflations, line-of-sight
smoothing and densifying, and the pursuit law is ``OraclePolicy.__call__`` with the
level replaced by the scene. On a scene made from a level, the grid and cell
arithmetic equal the engine's, so it drives the same episode as ``OraclePolicy``.
"""

from __future__ import annotations

import math

import gymnasium as gym
import numpy as np

from synthax.engine.grid import GRID_RESOLUTION, find_path
from synthax.oracle.policy import INFLATIONS, WAYPOINT_SPACING, _densify, _wrap
from synthax.scene.raster import cell_to_world, occupancy_grid, world_to_cell
from synthax.scene.schema import Bounds, Scene

from .scene_world import EGO


def plan_scene_path(scene: Scene) -> np.ndarray | None:
    """Smoothed route from the ego pose to its goal as an ``(n, 2)`` array of points, or None."""
    start = (scene.ego.pose[0], scene.ego.pose[1])
    goal = scene.ego.goal.position
    bounds = scene.bounds
    for inflation in INFLATIONS:
        blocked = occupancy_grid(scene, inflation=inflation)
        cells = find_path(blocked, world_to_cell(*start, bounds), world_to_cell(*goal, bounds))
        if cells is not None:
            points = [start] + [cell_to_world(c, bounds) for c in cells[1:-1]] + [goal]
            return _densify(_shortcut(points, blocked, bounds))
    return None


def _shortcut(points: list[tuple[float, float]], blocked: np.ndarray, bounds: Bounds) -> list[tuple[float, float]]:
    """Greedy line-of-sight smoothing, as ``synthax.oracle.policy._shortcut``."""
    smoothed = [points[0]]
    i = 0
    while i < len(points) - 1:
        j = len(points) - 1
        while j > i + 1 and not _visible(points[i], points[j], blocked, bounds):
            j -= 1
        smoothed.append(points[j])
        i = j
    return smoothed


def _visible(a: tuple[float, float], b: tuple[float, float], blocked: np.ndarray, bounds: Bounds) -> bool:
    n = max(1, math.ceil(math.dist(a, b) / (GRID_RESOLUTION / 2.0)))
    for t in np.linspace(0.0, 1.0, n + 1):
        if blocked[world_to_cell(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), bounds)]:
            return False
    return True


class SceneOracle:
    """Pure-pursuit route follower for a ``SceneEnv`` with a diffdrive ego.

    Call it with an observation (ignored) to get a normalized ``(left, right)`` wheel
    action. It plans when the environment loads a new scene and restarts the route
    at every episode start. It does not avoid actors. Without a route it returns zeros.
    """

    def __init__(self, env: gym.Env, lookahead: float = 0.6, slowdown: float = 0.5) -> None:
        self.env = env.unwrapped
        self.lookahead = lookahead
        self.slowdown = slowdown
        self.path: np.ndarray | None = None
        self._scene: Scene | None = None
        self._progress = 0

    def __call__(self, observation: np.ndarray | None = None) -> np.ndarray:
        env = self.env
        if env.scene is not self._scene:
            self._scene = env.scene
            self.path = plan_scene_path(env.scene)
        if env._steps == 0:  # a fixed scene is reused across episodes
            self._progress = 0
        if self.path is None:
            return np.zeros(2, dtype=np.float32)

        # From here on: OraclePolicy.__call__ with env.world.pose(EGO) for the robot pose.
        pose = env.world.pose(EGO)
        position = np.array([pose.x, pose.y])
        distances = np.linalg.norm(self.path - position, axis=1)
        window = distances[self._progress : self._progress + round(1.0 / WAYPOINT_SPACING)]
        self._progress += int(np.argmin(window))
        ahead = np.nonzero(distances[self._progress :] >= self.lookahead)[0]
        target = self.path[self._progress + ahead[0]] if len(ahead) else self.path[-1]

        c = env.config
        alpha = _wrap(math.atan2(target[1] - pose.y, target[0] - pose.x) - pose.yaw)
        if abs(alpha) > math.pi / 2.0:
            speed, yaw_rate = 0.0, math.copysign(c.max_yaw_rate / 2.0, alpha)
        else:
            curvature = 2.0 * math.sin(alpha) / max(float(np.linalg.norm(target - position)), 1e-6)
            speed = c.max_speed / (1.0 + self.slowdown * abs(curvature))
            yaw_rate = speed * curvature

        half_track = c.track_width / 2.0
        wheels = np.array([speed - yaw_rate * half_track, speed + yaw_rate * half_track]) / (
            c.wheel_radius * c.max_wheel_speed
        )
        wheels /= max(1.0, float(np.max(np.abs(wheels))))
        return wheels.astype(np.float32)
