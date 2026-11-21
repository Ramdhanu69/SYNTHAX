"""Policy-driven actors: a registered callable maps the actor's observation to a command."""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from synthax.scene.schema import ActorSpec

from .base import Actor, WorldView, register_actor

Policy = Callable[[np.ndarray], np.ndarray]

_POLICIES: dict[str, Policy] = {}


def register_policy(name: str, fn: Policy) -> None:
    """Make ``fn`` available to scene actors with ``{"type": "policy", "name": name}``.

    ``fn`` receives the actor's observation (the ego's layout, without sensor noise)
    and returns a normalized ``(left, right)`` wheel command in [-1, 1].
    """
    _POLICIES[name] = fn


def get_policy(name: str) -> Policy:
    if name not in _POLICIES:
        raise KeyError(f"no policy registered as {name!r}; registered: {sorted(_POLICIES)}")
    return _POLICIES[name]


@register_actor
class PolicyActor(Actor):
    """A diffdrive actor driven by a registered policy.

    The observation has the ego's layout: LiDAR, goal distance (scaled by the bounds
    diagonal), goal bearing sine and cosine, speed, yaw rate and the previous action.
    Scene format version 1 gives actors no goal of their own, so the goal is the
    scene's ego goal. Commands use the nominal wheel radius of the config.
    """

    behavior_type = "policy"

    def reset(self, spec: ActorSpec, rng: np.random.Generator) -> None:
        super().reset(spec, rng)
        self._policy = get_policy(spec.behavior.name)
        self._prev_action = np.zeros(2, dtype=np.float32)

    def observation(self, view: WorldView) -> np.ndarray:
        c = self.config
        pose = view.pose(self.id)
        scene = view.scene
        gx, gy = scene.ego.goal.position
        (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
        distance = math.hypot(gx - pose.x, gy - pose.y)
        bearing = math.atan2(gy - pose.y, gx - pose.x) - pose.yaw
        speed, yaw_rate = view.velocity(self.id)
        lidar = view.raycast(self.id, c.lidar_beams, c.lidar_range)[0] / c.lidar_range
        obs = np.concatenate(
            [
                lidar,
                [distance / math.hypot(x1 - x0, y1 - y0)],
                [math.sin(bearing), math.cos(bearing)],
                [speed / c.max_speed, yaw_rate / c.max_yaw_rate],
                self._prev_action,
            ]
        )
        low = np.concatenate([np.zeros(c.lidar_beams + 1), -np.ones(6)])
        return np.clip(obs, low, 1.0).astype(np.float32)

    def act(self, view: WorldView) -> tuple[float, float]:
        c = self.config
        action = np.clip(np.asarray(self._policy(self.observation(view)), dtype=np.float32), -1.0, 1.0)
        self._prev_action = action
        left, right = (float(a) * c.max_wheel_speed for a in action)
        return c.wheel_radius * (left + right) / 2.0, c.wheel_radius * (right - left) / c.track_width
