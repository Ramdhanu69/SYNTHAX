"""Validity guard: reject parameter sets that break the physics or leave the robot unable to move."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from ..engine.world import MAX_DRIVE_FORCE

if TYPE_CHECKING:
    from .sampler import DomainParams

GRAVITY = 9.81  # m/s^2, as in World
PROBE_SECONDS = 1.0  # per phase: straight ahead, then turning
MAX_TILT_DEG = 5.0
MIN_FRACTION = 0.5  # of the commanded speed and yaw rate


def check(params: DomainParams, probe: bool = False) -> tuple[bool, str]:
    """Return ``(ok, reason)``; ``reason`` is empty when ``ok``.

    Analytic rules: every value finite and inside its physical domain, and two
    necessary conditions for reaching half the commanded speed within the probe
    time: the steady wheel speed after backlash, and the traction-limited
    acceleration after the delay. With ``probe``, also run ``run_probe`` and
    reject NaN, tilt above ``MAX_TILT_DEG``, or less than ``MIN_FRACTION`` of the
    commanded speed or yaw rate. Both use the default ``EnvConfig``.
    """
    from ..env import EnvConfig  # imported here because the environment imports this package

    c = EnvConfig()
    bad = [name for name, value in params.to_dict().items() if not math.isfinite(value)]
    if bad:
        return False, f"not finite: {', '.join(bad)}"
    if params.mass <= 0.0:
        return False, "mass must be positive"
    if params.lateral_friction < 0.0:
        return False, "lateral_friction must be non-negative"
    if params.wheel_radius <= 0.0:
        return False, "wheel_radius must be positive"
    if params.command_delay_steps < 0 or params.command_delay_steps != int(params.command_delay_steps):
        return False, "command_delay_steps must be a whole number >= 0"
    if params.backlash < 0.0:
        return False, "backlash must be non-negative"
    if params.lidar_noise_std < 0.0:
        return False, "lidar_noise_std must be non-negative"
    if not 0.0 <= params.lidar_dropout <= 1.0:
        return False, "lidar_dropout must be in [0, 1]"

    target = MIN_FRACTION * c.max_speed
    top_speed = (1.0 - params.backlash / 2.0) * params.wheel_radius * c.max_wheel_speed
    if top_speed < target:
        return False, f"top speed {top_speed:.3f} m/s is below {target:.3f} m/s"
    accel = min(MAX_DRIVE_FORCE, params.lateral_friction * params.mass * GRAVITY) / params.mass
    reachable = accel * (PROBE_SECONDS - params.command_delay_steps / c.control_hz)
    if reachable < target:
        return False, f"traction: at most {reachable:.3f} m/s within {PROBE_SECONDS:g} s, need {target:.3f}"

    if probe:
        reason = probe_reason(run_probe(params))
        if reason:
            return False, reason
    return True, ""


def probe_reason(result: dict[str, float | bool]) -> str:
    """Why a ``run_probe`` result is rejected, or an empty string if it passes."""
    if not result["finite"]:
        return "probe: non-finite state"
    if result["max_tilt_deg"] > MAX_TILT_DEG:
        return f"probe: tilt {result['max_tilt_deg']:.2f} degrees"
    if result["speed_fraction"] < MIN_FRACTION:
        return f"probe: reached {result['speed_fraction']:.2f} of the commanded speed"
    if result["yaw_fraction"] < MIN_FRACTION:
        return f"probe: reached {result['yaw_fraction']:.2f} of the commanded yaw rate"
    return ""


def run_probe(params: DomainParams) -> dict[str, float | bool]:
    """Drive the environment on an empty floor: 1 s full speed ahead, then 1 s full turn on the spot.

    Goes through the same action chain as an agent (delay, backlash, real wheel
    radius, force actuation). Returns ``finite``, ``max_tilt_deg`` (sampled every
    control step), and the best forward speed and yaw rate reached, as fractions
    of the commanded ``max_speed`` and ``max_yaw_rate`` (nominal mapping).
    """
    from ..env import EnvConfig, SynthaxEnv  # imported here because the environment imports this package

    c = EnvConfig(n_obstacles=0)
    steps = round(PROBE_SECONDS * c.control_hz)
    phases = (((1.0, 1.0), "speed_fraction", c.max_speed), ((-1.0, 1.0), "yaw_fraction", c.max_yaw_rate))
    result: dict[str, float | bool] = {"finite": True, "max_tilt_deg": 0.0, "speed_fraction": 0.0, "yaw_fraction": 0.0}
    env = SynthaxEnv(c)
    try:
        env.reset(seed=0, options={"level_seed": 0, "params": params})
        for action, key, commanded in phases:
            for _ in range(steps):
                env.step(np.array(action, dtype=np.float32))
                pose = env.world.robot_pose()
                speed, yaw_rate = env.world.robot_velocity()
                tilt = env.world.robot_tilt()
                if not all(math.isfinite(v) for v in (pose.x, pose.y, pose.yaw, speed, yaw_rate, tilt)):
                    result["finite"] = False
                    return result
                result["max_tilt_deg"] = max(result["max_tilt_deg"], tilt)
                measured = speed if key == "speed_fraction" else yaw_rate
                result[key] = max(result[key], measured / commanded)
    finally:
        env.close()
    return result
