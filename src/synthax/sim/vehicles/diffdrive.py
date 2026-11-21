"""The differential-drive robot of ``synthax.engine.World`` as a scene vehicle."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import pybullet as p

from synthax.engine.geometry import Pose2D
from synthax.engine.world import ROBOT_HALF_EXTENTS, RobotParams

from .base import Vehicle, register_vehicle
from .tyre import tyre_force_step

_PARAM_KEYS = ("mass", "lateral_friction")


@register_vehicle
class DiffDriveVehicle(Vehicle):
    """A box body driven by tyre forces. Command: forward speed (m/s) and yaw rate (rad/s).

    ``params`` may set ``mass`` and ``lateral_friction``; the defaults are ``RobotParams()``.
    """

    type_name = "diffdrive"
    action_dim = 2
    half_extents = ROBOT_HALF_EXTENTS

    def __init__(self, params: dict[str, Any] | None = None) -> None:
        super().__init__()
        params = params or {}
        for key in params:
            if key not in _PARAM_KEYS:
                raise ValueError(f"diffdrive: unknown parameter {key!r}; known: {list(_PARAM_KEYS)}")
        self._params = RobotParams(**params)

    @property
    def params(self) -> RobotParams:
        return self._params

    def spawn(self, cid: int, pose: Pose2D) -> int:
        # The PyBullet calls of World._spawn_robot, unchanged.
        hx, hy, hz = self.half_extents
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, hz], physicsClientId=cid)
        orientation = p.getQuaternionFromEuler([0.0, 0.0, pose.yaw])
        body = p.createMultiBody(
            baseMass=self._params.mass,
            baseCollisionShapeIndex=shape,
            basePosition=[pose.x, pose.y, hz],
            baseOrientation=orientation,
            physicsClientId=cid,
        )
        p.changeDynamics(body, -1, lateralFriction=self._params.lateral_friction, physicsClientId=cid)
        self.cid, self.body = cid, body
        return body

    def actuate(self, command: Sequence[float], timestep: float, gravity: float) -> None:
        speed, yaw_rate = command
        tyre_force_step(self.cid, self.body, speed, yaw_rate, self._params, timestep, gravity)  # type: ignore[arg-type]
