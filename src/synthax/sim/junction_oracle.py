"""``JunctionOracle``: a scripted driver for the junction with privileged state.

It follows the scene's ``ego_route`` by pure pursuit, stops with its front bumper at the
stop line (where the route enters the conflict zone), and goes only when a prediction of
the cross traffic says the ego can clear the zone with a margin. After that it keeps to
the route, follows the car ahead and brakes for anything close on its path.

Gap check (``clear_to_go``): the ego is assumed to start from rest after a reaction
delay at a gentle acceleration, and is swept along its route until its rear is past the
zone. Each active bot may be anywhere between its current place on its route (it may
stop) and the farthest place it could reach (its start delay, its current speed rising
at the car's acceleration to its route speed), ``TIME_MARGIN`` seconds early. The ego
waits while any such bot place comes within ``LENGTH_SAFE`` along and ``WIDTH_SAFE``
across the ego's predicted pose. Privileged: it reads every bot's route, speed, start
delay, pose and speed, and the car's own target speed.
"""

from __future__ import annotations

import math

import gymnasium as gym
import numpy as np

from .actors.traffic import FOLLOW_HEADING, Track, follow_limit, pursuit_steer
from .scene_world import EGO
from .vehicles.car import ACCEL, BRAKE, HALF_EXTENTS, TOP_SPEED

CRUISE = 1.0  # m/s; also below the turn limit sqrt(1.5 m/s^2 x 0.7 m)
LATERAL_ACCEL = 1.5  # m/s^2
STOP_DECEL = 1.5  # m/s^2, approaching the stop line
STOP_GAP = 0.05  # m between the front bumper and the stop line
STOPPED = 0.05  # m/s
FOLLOW_GAP = 0.3  # m behind a car going the same way
EMERGENCY_GAP = 0.1  # m in front of anything else on the route
PREDICT_ACCEL = 1.0  # m/s^2, the ego's assumed acceleration from the stop line
PREDICT_REACTION = 0.2  # s before the ego is assumed to move
TIME_MARGIN = 0.5  # s: bots are assumed this much early
LENGTH_SAFE = 0.85  # m along the ego's heading (two half-lengths plus 0.35 m)
WIDTH_SAFE = 0.45  # m across it (half a width plus a half-length plus 0.08 m)
DT = 0.1  # s, prediction step


class JunctionOracle:
    """Drive a car ego through a junction scene in a ``CarSceneEnv`` (or a subclass).

    Call it with an observation (ignored) to get the normalized ``(steer, throttle)``.
    ``phase`` is ``approach``, ``wait`` (at the stop line) or ``go``.
    """

    def __init__(self, env: gym.Env) -> None:
        self.env = env.unwrapped
        self._scene = None
        self.phase = "approach"

    def _start(self) -> None:
        scene = self.env.scene
        self._scene = scene
        route = next(p for p in scene.paths if p.id == "ego_route")
        self.track = Track(route.points)
        self.span = self.track.zone_span(float(scene.metadata["zone"][1][0]))
        self.stop_s = self.span[0] - HALF_EXTENTS[0] - STOP_GAP  # type: ignore[index]
        self.bots = {a.id: (Track(a.behavior.points), a.behavior) for a in scene.actors}
        self.progress = 0.0
        self.phase = "approach"
        self._sweep: tuple | None = None

    def __call__(self, observation: np.ndarray | None = None) -> np.ndarray:
        env = self.env
        if env.scene is not self._scene or env._steps == 0:
            self._start()
        pose = env.world.pose(EGO)
        self.progress, _ = self.track.project(pose.x, pose.y, self.progress, self.progress + 1.0)
        steer, curvature = pursuit_steer(self.track, self.progress, pose.x, pose.y, pose.yaw)
        speed = min(CRUISE, math.sqrt(LATERAL_ACCEL / max(abs(curvature), 1e-6)))

        if self.phase == "approach":
            to_line = self.stop_s - self.progress
            speed = min(speed, math.sqrt(2.0 * STOP_DECEL * max(0.0, to_line)))
            if to_line < 0.1 and env.world.velocity(EGO)[0] < STOPPED:
                self.phase = "wait"
        if self.phase == "wait":
            if self.clear_to_go():
                self.phase = "go"
            else:
                speed = 0.0

        others = [(pose.x, pose.y, pose.yaw) for pose in map(env.world.pose, self._active())]
        speed = min(speed, follow_limit(self.track, self.progress, others, FOLLOW_GAP, FOLLOW_HEADING))
        speed = min(speed, follow_limit(self.track, self.progress, others, EMERGENCY_GAP))
        return np.array([steer, self._throttle(speed)], dtype=np.float32)

    def _throttle(self, speed: float) -> float:
        error = min(speed, TOP_SPEED) - self.env.world.ego.target_speed
        rate = ACCEL if error > 0.0 else BRAKE
        return max(-1.0, min(1.0, error * self.env.config.control_hz / rate))

    def _active(self) -> list[str]:
        return [vid for vid in self.bots if vid not in self.env.world.despawned]

    # ---------------------------------------------------------------- gap check

    def ego_sweep(self) -> np.ndarray:
        """Predicted ego (x, y, heading) every ``DT`` from now until its rear is past the zone."""
        end = self.span[1] + HALF_EXTENTS[0] + 0.2  # type: ignore[index]
        s, v, t, poses = self.progress, 0.0, 0.0, []
        while s < end:
            poses.append(self.track.at(s))
            t += DT
            if t > PREDICT_REACTION:
                v = min(CRUISE, v + PREDICT_ACCEL * DT)
            s += v * DT
        return np.array(poses)

    def clear_to_go(self) -> bool:
        # The sweep depends only on the route position, which stays put while the ego waits.
        if self._sweep is None or self._sweep[0] != self.progress:
            sweep = self.ego_sweep()
            self._sweep = (self.progress, sweep, np.arange(len(sweep)) * DT, np.cos(sweep[:, 2]), np.sin(sweep[:, 2]))
        _, sweep, times, cos_h, sin_h = self._sweep
        now = self.env._steps / self.env.config.control_hz
        for vid in self._active():
            track, behavior = self.bots[vid]
            pose = self.env.world.pose(vid)
            s0, _ = track.project(pose.x, pose.y)
            v0 = max(0.0, self.env.world.velocity(vid)[0])
            v_max = max(v0, behavior.speed)
            moving = np.clip(times + TIME_MARGIN - max(0.0, behavior.start_delay - now), 0.0, None)
            t_ramp = np.minimum(moving, (v_max - v0) / ACCEL)
            reach = s0 + v0 * t_ramp + 0.5 * ACCEL * t_ramp**2 + v_max * (moving - t_ramp)
            lo = int(np.searchsorted(track.s, s0))
            hi = int(np.searchsorted(track.s, reach.max(), side="right"))
            points, s_points = track.points[lo:hi], track.s[lo:hi]
            if not len(points):
                continue
            dx = points[None, :, 0] - sweep[:, None, 0]
            dy = points[None, :, 1] - sweep[:, None, 1]
            along = np.abs(dx * cos_h[:, None] + dy * sin_h[:, None])
            across = np.abs(-dx * sin_h[:, None] + dy * cos_h[:, None])
            possible = s_points[None, :] <= reach[:, None]
            if np.any(possible & (along < LENGTH_SAFE) & (across < WIDTH_SAFE)):
                return False
        return True
