"""Scripted actors: ``stationary``, ``constant_velocity`` and ``waypoints``."""

from __future__ import annotations

import math

import numpy as np

from synthax.oracle.policy import _wrap
from synthax.scene.schema import ActorSpec

from .base import Actor, WorldView, register_actor

REACH = 0.15  # m: a waypoint closer than this counts as reached
SLOWDOWN = 0.5  # speed is divided by 1 + SLOWDOWN * |curvature in 1/m|, as in OraclePolicy
ARRIVE_GAIN = 1.0  # 1/s: speed limit per metre left to a final stop point
GAP_GAIN = 1.0  # 1/s: speed limit per metre of gap beyond follow_gap
GAP_BEAMS = 5
GAP_FOV = 0.6  # rad, centred on the heading
GAP_LOOKAHEAD = 2.0  # m beyond follow_gap that the gap rays reach


@register_actor
class Stationary(Actor):
    """Holds its start pose (the tyre controller brakes it to zero speed)."""

    behavior_type = "stationary"

    def act(self, view: WorldView) -> tuple[float, float]:
        return 0.0, 0.0


@register_actor
class ConstantVelocity(Actor):
    """Waits ``start_delay`` seconds, then drives straight ahead at ``speed``."""

    behavior_type = "constant_velocity"

    def act(self, view: WorldView) -> tuple[float, float]:
        b = self.spec.behavior  # type: ignore[union-attr]
        if view.time < b.start_delay:
            return 0.0, 0.0
        return b.speed, 0.0


@register_actor
class WaypointFollower(Actor):
    """Pure pursuit on the behaviour's points at ``speed``, after ``start_delay``.

    After the last point it starts over (``loop``), stops there (``on_finish: stop``)
    or leaves the scene (``on_finish: despawn``). With ``follow_gap`` > 0 it slows
    down and stops so the gap from its front to any body ahead stays at least that large.
    """

    behavior_type = "waypoints"

    def reset(self, spec: ActorSpec, rng: np.random.Generator) -> None:
        super().reset(spec, rng)
        self._index = 0
        self.finished = False

    def act(self, view: WorldView) -> tuple[float, float]:
        b = self.spec.behavior  # type: ignore[union-attr]
        if self.finished or view.time < b.start_delay:
            return 0.0, 0.0
        pose = view.pose(self.id)
        points = b.points
        last = len(points) - 1
        for _ in range(len(points)):  # bounded: a loop whose points are all reached must not spin
            if math.dist(points[self._index], (pose.x, pose.y)) >= REACH:
                break
            if self._index < last:
                self._index += 1
            elif b.loop:
                self._index = 0
            else:
                self.finished = True
                self.despawned = b.on_finish == "despawn"
                return 0.0, 0.0
        tx, ty = points[self._index]
        distance = math.hypot(tx - pose.x, ty - pose.y)
        alpha = _wrap(math.atan2(ty - pose.y, tx - pose.x) - pose.yaw)
        max_yaw_rate = self.config.max_yaw_rate
        if abs(alpha) > math.pi / 2.0:  # target behind: turn on the spot
            speed, yaw_rate = 0.0, math.copysign(max_yaw_rate / 2.0, alpha)
        else:
            curvature = 2.0 * math.sin(alpha) / max(distance, 1e-6)
            speed = b.speed / (1.0 + SLOWDOWN * abs(curvature))
            if self._index == last and not b.loop:
                speed = min(speed, ARRIVE_GAIN * distance)
            yaw_rate = max(-max_yaw_rate, min(max_yaw_rate, speed * curvature))
        if b.follow_gap > 0.0:
            speed = min(speed, self._gap_limit(view, b.follow_gap))
        return speed, yaw_rate

    def _gap_limit(self, view: WorldView, follow_gap: float) -> float:
        front = view.half_extents(self.id)[0]
        distances, hits = view.raycast(self.id, GAP_BEAMS, front + follow_gap + GAP_LOOKAHEAD, GAP_FOV)
        if not (hits >= 0).any():
            return math.inf
        gap = float(distances[hits >= 0].min()) - front
        return max(0.0, GAP_GAIN * (gap - follow_gap))
