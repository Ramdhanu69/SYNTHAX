"""Traffic bots for car scenes: a car that follows its waypoint route like a driver.

``TrafficCar`` is the ``waypoints`` behaviour for an actor whose vehicle is a car (the
environment picks it; it is not in the actor registry, which keeps ``WaypointFollower``
for diffdrive actors). Compared with ``WaypointFollower`` it adds:

- car commands: pure pursuit to a steering angle, and a speed controller that turns a
  wanted speed into throttle by replaying the car's own target-speed update;
- a curvature speed limit (lateral acceleration at most ``LATERAL_ACCEL``);
- following: the gap is measured along its own route to vehicles that are on the route
  ahead and heading the same way (within ``FOLLOW_HEADING``), not to walls, so a bot
  near the arena edge never stops for the wall;
- a junction rule when the scene's metadata has a ``zone`` (the conflict square) and
  ``bots`` (each bot's entry arm): a bot waits before the zone while a bot from another
  arm claims it, or while a bot from another arm with a lower scene index is about to
  enter. A bot claims the zone while it moves with its front within its braking
  distance of the entry, and once its front is inside. Bots never wait for the ego.
"""

from __future__ import annotations

import math

import numpy as np

from synthax.oracle.policy import _wrap
from synthax.scene.schema import ActorSpec

from ..scene_world import EGO
from ..vehicles.car import ACCEL, BRAKE, HALF_EXTENTS, MAX_STEER, TOP_SPEED, WHEELBASE
from .base import WorldView
from .scripted import WaypointFollower

SPACING = 0.05  # m between the points of a densified route
LOOKAHEAD = 0.5  # m, pure pursuit
REACH = 0.15  # m before the route end counts as arrived
LATERAL_ACCEL = 1.5  # m/s^2
CORRIDOR = 0.35  # m: a vehicle this close to the route counts as on it
FOLLOW_HEADING = math.radians(75.0)
GAP_GAIN = 1.0  # 1/s, as WaypointFollower: speed limit per metre of gap beyond follow_gap
CLAIM_DECEL = 3.0  # m/s^2: braking assumed when deciding whether a bot can still stop
CLAIM_MARGIN = 0.1  # m
CLAIM_SPEED = 0.05  # m/s: a slower bot outside the zone is not entering it
STOP_MARGIN = 0.25  # m before the zone where a waiting bot stops (it overshoots by up to about 0.15 m)
APPROACH = 0.8  # m: a bot whose front is this close to the zone is about to enter
CAR_LENGTH = 2.0 * HALF_EXTENTS[0]


class Track:
    """A polyline densified to ``SPACING`` with the arc length ``s`` of every point."""

    def __init__(self, points) -> None:  # type: ignore[no-untyped-def]
        pts = np.asarray(points, dtype=float)
        dense = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            n = max(1, math.ceil(float(np.linalg.norm(b - a)) / SPACING))
            dense.extend(a + (b - a) * (i / n) for i in range(1, n + 1))
        self.points = np.array(dense)
        self.s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(self.points, axis=0), axis=1))])
        self.length = float(self.s[-1])
        d = np.diff(self.points, axis=0)
        headings = np.arctan2(d[:, 1], d[:, 0])
        self.headings = np.concatenate([headings, headings[-1:]])
        self._at = list(zip(self.points[:, 0].tolist(), self.points[:, 1].tolist(), self.headings.tolist()))

    # Array methods, not np.searchsorted / np.argmin: same result without numpy's dispatch wrapper.
    def project(self, x: float, y: float, s_min: float = 0.0, s_max: float = math.inf) -> tuple[float, float]:
        """Arc length and distance of the route point nearest to (x, y) within [s_min, s_max]."""
        lo = int(self.s.searchsorted(s_min))
        hi = int(self.s.searchsorted(s_max, side="right"))
        if hi <= lo:
            return self.length, math.inf
        d = np.hypot(self.points[lo:hi, 0] - x, self.points[lo:hi, 1] - y)
        i = int(d.argmin())
        return float(self.s[lo + i]), float(d[i])

    def at(self, s: float) -> tuple[float, float, float]:
        """Point and heading at arc length ``s`` (clipped to the route)."""
        return self._at[min(int(self.s.searchsorted(s)), len(self._at) - 1)]

    def zone_span(self, half: float) -> tuple[float, float] | None:
        """Arc lengths where the route enters and leaves the square |x|, |y| <= half."""
        inside = np.nonzero((np.abs(self.points[:, 0]) <= half) & (np.abs(self.points[:, 1]) <= half))[0]
        if not len(inside):
            return None
        return float(self.s[inside[0]]), float(self.s[inside[-1]])


class SpeedController:
    """Throttle for a wanted speed, replaying the car's target-speed update per control step."""

    def __init__(self, control_hz: float) -> None:
        self.dt = 1.0 / control_hz
        self.target = 0.0

    def throttle(self, speed: float) -> float:
        error = min(max(speed, 0.0), TOP_SPEED) - self.target
        command = max(-1.0, min(1.0, error / ((ACCEL if error > 0.0 else BRAKE) * self.dt)))
        rate = ACCEL if command > 0.0 else BRAKE
        self.target = max(0.0, min(TOP_SPEED, self.target + command * rate * self.dt))
        return command


def pursuit_steer(track: Track, s: float, x: float, y: float, yaw: float) -> tuple[float, float]:
    """Normalized steering and the path curvature (1/m) to the route point ``LOOKAHEAD`` ahead."""
    tx, ty, _ = track.at(s + LOOKAHEAD)
    distance = max(math.hypot(tx - x, ty - y), 1e-6)
    curvature = 2.0 * math.sin(_wrap(math.atan2(ty - y, tx - x) - yaw)) / distance
    return max(-1.0, min(1.0, math.atan(WHEELBASE * curvature) / MAX_STEER)), curvature


def follow_limit(
    track: Track, s: float, others: list[tuple[float, float, float]], follow_gap: float, heading_limit: float = math.pi
) -> float:
    """Speed limit from the nearest vehicle (x, y, yaw) on the route ahead, beyond ``follow_gap``.

    Only vehicles within ``heading_limit`` of the route's heading where they are count.
    """
    s_max = s + CAR_LENGTH + follow_gap + 2.0
    # The route points in [s, s_max] lie within s_max - s of the point at s, so a vehicle
    # farther than that plus CORRIDOR is off the route ahead and needs no projection
    # (the 0.1 m margin keeps rounding out of the decision).
    cx, cy, _ = track.at(s)
    reach = s_max - s + CORRIDOR + 0.1
    limit = math.inf
    for x, y, yaw in others:
        if math.hypot(x - cx, y - cy) > reach:
            continue
        s_other, lateral = track.project(x, y, s, s_max)
        if lateral > CORRIDOR or s_other <= s or abs(_wrap(yaw - track.at(s_other)[2])) > heading_limit:
            continue
        limit = min(limit, max(0.0, GAP_GAIN * (s_other - s - CAR_LENGTH - follow_gap)))
    return limit


class TrafficCar(WaypointFollower):
    """A car bot on its ``waypoints`` route (see the module docstring)."""

    def reset(self, spec: ActorSpec, rng: np.random.Generator) -> None:
        super().reset(spec, rng)
        self.track = Track(spec.behavior.points)
        self.progress = 0.0
        self._speed = SpeedController(self.config.control_hz)
        self._others: list[str] | None = None
        self._holding = False
        self._zone: float | None = None
        self._bots: dict[str, tuple[Track, tuple[float, float] | None, str, float, int]] = {}

    def _setup(self, view: WorldView) -> None:
        """Read the other vehicles and the junction from the scene (once per episode)."""
        scene = view.scene
        self._others = [EGO] + [a.id for a in scene.actors if a.id != self.id]
        meta = scene.metadata
        if "zone" in meta and "bots" in meta:
            self._zone = float(meta["zone"][1][0])
            for i, a in enumerate(scene.actors):
                if a.id in meta["bots"]:
                    track = Track(a.behavior.points)
                    entry = meta["bots"][a.id]["from"]
                    self._bots[a.id] = (track, track.zone_span(self._zone), entry, a.behavior.start_delay, i)

    def act(self, view: WorldView) -> tuple[float, float]:
        b = self.spec.behavior  # type: ignore[union-attr]
        if self._others is None:
            self._setup(view)
        if self.finished or view.time < b.start_delay:
            return 0.0, self._speed.throttle(0.0)
        pose = view.pose(self.id)
        self.progress, _ = self.track.project(pose.x, pose.y, self.progress, self.progress + 1.0)
        if self.progress >= self.track.length - REACH:
            if b.loop:
                self.progress = 0.0
            else:
                self.finished = True
                self.despawned = b.on_finish == "despawn"
                return 0.0, self._speed.throttle(0.0)

        steer, curvature = pursuit_steer(self.track, self.progress, pose.x, pose.y, pose.yaw)
        speed = min(b.speed, math.sqrt(LATERAL_ACCEL / max(abs(curvature), 1e-6)))
        if not b.loop and b.on_finish == "stop":
            speed = min(speed, self.track.length - self.progress)
        if b.follow_gap > 0.0:
            others = [_xy_yaw(view, v) for v in self._others]  # type: ignore[union-attr]
            speed = min(speed, follow_limit(self.track, self.progress, others, b.follow_gap, FOLLOW_HEADING))
        speed = min(speed, self._zone_limit(view))
        return steer, self._speed.throttle(speed)

    # ------------------------------------------------------------ junction rule

    def _zone_state(self, view: WorldView, vid: str) -> str:
        """``claim``, ``approach`` or ``far`` before the zone; ``clear`` past it or not started."""
        track, span, _, delay, _ = self._bots[vid]
        pose = view.pose(vid)
        if span is None or view.time < delay or abs(pose.x) > 1e3:  # despawned bodies are far away
            return "clear"
        s, _ = track.project(pose.x, pose.y)
        if s - HALF_EXTENTS[0] > span[1]:
            return "clear"
        front_to_entry = span[0] - s - HALF_EXTENTS[0]
        speed = max(0.0, view.velocity(vid)[0])
        if front_to_entry <= 0.0 or (
            speed > CLAIM_SPEED and front_to_entry <= speed * speed / (2.0 * CLAIM_DECEL) + CLAIM_MARGIN
        ):
            return "claim"
        return "approach" if front_to_entry <= APPROACH else "far"

    def _zone_limit(self, view: WorldView) -> float:
        if self._zone is None or self.id not in self._bots:
            return math.inf
        state = self._zone_state(view, self.id)
        # A bot braking for the zone may look like a claim by its speed; it keeps waiting.
        if state in ("far", "clear") or (state == "claim" and not self._holding):
            self._holding = False
            return math.inf
        _, span, entry, _, mine = self._bots[self.id]
        for vid, (_, _, other_entry, _, index) in self._bots.items():
            if vid == self.id or other_entry == entry:
                continue
            other = self._zone_state(view, vid)
            if other == "claim" or (other == "approach" and index < mine):
                self._holding = True
                distance = span[0] - self.progress - HALF_EXTENTS[0] - STOP_MARGIN  # type: ignore[index]
                return math.sqrt(2.0 * CLAIM_DECEL * max(0.0, distance))
        self._holding = False
        return math.inf


def _xy_yaw(view: WorldView, vid: str) -> tuple[float, float, float]:
    pose = view.pose(vid)
    return pose.x, pose.y, pose.yaw
