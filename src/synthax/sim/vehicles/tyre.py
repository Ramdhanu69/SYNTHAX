"""The force controller of ``World.drive_force`` as a function of a body.

Copied from the frozen ``synthax.engine.world.World.drive_force`` (the same reads and
arithmetic in the same order), so a body driven through this function follows a
bit-identical trajectory. Keep the two in step by hand; the frozen one never changes.
"""

from __future__ import annotations

import math

import pybullet as p

from synthax.engine.world import HALF_TRACK, MAX_DRIVE_FORCE, SPEED_GAIN, YAW_GAIN, RobotParams


def body_state(cid: int, robot: int) -> tuple:
    """Position, yaw, linear and angular velocity of a body, read as ``World.drive_force`` reads them."""
    position, orientation = p.getBasePositionAndOrientation(robot, physicsClientId=cid)
    yaw = p.getEulerFromQuaternion(orientation)[2]
    linear, angular = p.getBaseVelocity(robot, physicsClientId=cid)
    return position, yaw, linear, angular


def tyre_force_step(
    cid: int,
    robot: int,
    speed: float,
    turn_rate: float,
    params: RobotParams,
    timestep: float,
    gravity: float,
    state: tuple | None = None,
) -> None:
    """Track a forward speed (m/s) and yaw rate (rad/s) with tyre forces, for one physics step.

    See ``World.drive_force`` for the model. PyBullet clears external forces after
    every physics step, so call this once per step. ``state`` is this step's
    ``body_state(cid, robot)`` when the caller has already read it.
    """
    if state is None:
        state = body_state(cid, robot)
    position, yaw, (vx, vy, _), (_, _, yaw_rate) = state
    cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
    forward = vx * cos_yaw + vy * sin_yaw
    sideways = -vx * sin_yaw + vy * cos_yaw

    grip = params.lateral_friction * params.mass * -gravity
    f_forward = _clip(SPEED_GAIN * (speed - forward), MAX_DRIVE_FORCE)
    f_side = -params.mass * sideways / timestep  # stops all side-slip if grip allows
    total = math.hypot(f_forward, f_side)
    if total > grip:
        f_forward *= grip / total
        f_side *= grip / total
    torque = _clip(YAW_GAIN * (turn_rate - yaw_rate), min(MAX_DRIVE_FORCE, grip) * HALF_TRACK)

    force = [f_forward * cos_yaw - f_side * sin_yaw, f_forward * sin_yaw + f_side * cos_yaw, 0.0]
    p.applyExternalForce(robot, -1, force, position, p.WORLD_FRAME, physicsClientId=cid)
    p.applyExternalTorque(robot, -1, [0.0, 0.0, torque], p.WORLD_FRAME, physicsClientId=cid)


def _clip(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))
