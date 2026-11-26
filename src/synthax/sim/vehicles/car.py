"""A model-scale car: steering angle and a target speed, driven through the tyre forces.

Command (normalized, both in [-1, 1]): ``(steer, throttle)``. ``steer`` sets the target
steering angle as a fraction of ``MAX_STEER``; the angle follows it at ``STEER_RATE``.
``throttle`` above 0 raises a target speed at ``throttle * ACCEL``, below 0 lowers it at
``|throttle| * BRAKE``; the target stays in ``[0, TOP_SPEED]`` (no reverse). Every physics
step the tyre controller tracks ``speed_scale * target speed`` and the yaw rate
``measured forward speed * tan(steering angle) / WHEELBASE``, so mass and grip still
limit what the car achieves (low grip means understeer and slides).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pybullet as p

from synthax.engine.geometry import Pose2D

from .base import Vehicle, register_vehicle
from .tyre import body_state, tyre_force_step

HALF_EXTENTS = (0.25, 0.12, 0.05)  # m: length, width, height (half-extents)
WHEELBASE = 0.30  # m
MAX_STEER = math.radians(30.0)  # rad
STEER_RATE = 3.0  # rad/s
TOP_SPEED = 1.5  # m/s
ACCEL = 2.0  # m/s^2, target-speed rise at full throttle
BRAKE = 4.0  # m/s^2, target-speed fall at full brake


@dataclass(frozen=True)
class CarParams:
    """``speed_scale`` multiplies the target speed the tyres track: a speedometer
    calibration error (the environment sets it to ``wheel_radius / nominal``)."""

    mass: float = 1.2  # kg
    lateral_friction: float = 0.8  # tyre grip; also car-wall contacts
    speed_scale: float = 1.0

    def __post_init__(self) -> None:
        if self.mass <= 0.0:
            raise ValueError("mass must be positive")
        if self.lateral_friction < 0.0:
            raise ValueError("lateral_friction must be non-negative")
        if self.speed_scale <= 0.0:
            raise ValueError("speed_scale must be positive")


_PARAM_KEYS = ("mass", "lateral_friction", "speed_scale")


@register_vehicle
class CarVehicle(Vehicle):
    """A box body with a steering angle and a target speed (see the module docstring)."""

    type_name = "car"
    action_dim = 2
    half_extents = HALF_EXTENTS

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        super().__init__()
        params = params or {}
        for key in params:
            if key not in _PARAM_KEYS:
                raise ValueError(f"car: unknown parameter {key!r}; known: {list(_PARAM_KEYS)}")
        self._params = CarParams(**params)
        self.steering = 0.0  # rad
        self.target_speed = 0.0  # m/s, before speed_scale

    @property
    def params(self) -> CarParams:
        return self._params

    def spawn(self, cid: int, pose: Pose2D) -> int:
        hx, hy, hz = self.half_extents
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, hz], physicsClientId=cid)
        body = p.createMultiBody(
            baseMass=self._params.mass,
            baseCollisionShapeIndex=shape,
            basePosition=[pose.x, pose.y, hz],
            baseOrientation=p.getQuaternionFromEuler([0.0, 0.0, pose.yaw]),
            physicsClientId=cid,
        )
        p.changeDynamics(body, -1, lateralFriction=self._params.lateral_friction, physicsClientId=cid)
        self.cid, self.body = cid, body
        self.steering = 0.0
        self.target_speed = 0.0
        return body

    def actuate(self, command: Sequence[float], timestep: float, gravity: float) -> None:
        steer, throttle = (max(-1.0, min(1.0, float(c))) for c in command)
        step = STEER_RATE * timestep
        self.steering += max(-step, min(step, steer * MAX_STEER - self.steering))
        rate = ACCEL if throttle > 0.0 else BRAKE
        self.target_speed = max(0.0, min(TOP_SPEED, self.target_speed + throttle * rate * timestep))
        # One read of the body per physics step: the tyre step reuses it.
        state = body_state(self.cid, self.body)  # type: ignore[arg-type]
        _, yaw, (vx, vy, _), _ = state
        forward = vx * math.cos(yaw) + vy * math.sin(yaw)  # as Vehicle.velocity()
        yaw_rate = forward * math.tan(self.steering) / WHEELBASE
        speed = self._params.speed_scale * self.target_speed
        tyre_force_step(self.cid, self.body, speed, yaw_rate, self._params, timestep, gravity, state)  # type: ignore[arg-type]
