"""The copied force controller drives a body exactly like the frozen ``World.drive_force``."""

import math

import pytest

from synthax.engine import RobotParams, World, generate_level
from synthax.sim.vehicles import tyre_force_step

CORNERS = [RobotParams(mass=m, lateral_friction=f) for m in (0.2, 5.0) for f in (0.05, 1.5)]


def _trajectory(params: RobotParams, use_copy: bool) -> list:
    level = generate_level(3)
    out = []
    with World() as world:
        world.load(level, params)
        for i in range(400):
            speed = 1.0 if i < 250 else -0.5
            turn = 3.0 * math.sin(i / 40.0)
            if use_copy:
                tyre_force_step(world.client_id, world._robot_id, speed, turn, params, world.timestep, world.gravity)
            else:
                world.drive_force(speed, turn)
            world.step()
            pose = world.robot_pose()
            out.append((pose.x, pose.y, pose.yaw, *world.robot_velocity()))
    return out


@pytest.mark.parametrize("params", CORNERS, ids=lambda p: f"m{p.mass}-f{p.lateral_friction}")
def test_copy_gives_identical_trajectory(params):
    assert _trajectory(params, use_copy=True) == _trajectory(params, use_copy=False)
