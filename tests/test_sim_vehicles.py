"""Vehicle registry and the diffdrive vehicle against the frozen robot."""

import pybullet as p
import pytest

from synthax.engine import RobotParams, World, generate_level
from synthax.scene import VehicleSpec
from synthax.sim.vehicles import DiffDriveVehicle, make_vehicle


@pytest.mark.parametrize("kind", ["car", "pedestrian", "drone"])
def test_known_but_unimplemented_types_are_rejected(kind):
    with pytest.raises(NotImplementedError, match=f"'{kind}' is not implemented yet"):
        make_vehicle(VehicleSpec(type=kind))


def test_unknown_type_and_unknown_parameter_are_rejected():
    with pytest.raises(ValueError, match="unknown vehicle type 'tank'"):
        make_vehicle(VehicleSpec(type="tank"))
    with pytest.raises(ValueError, match="unknown parameter 'wheels'"):
        make_vehicle(VehicleSpec(type="diffdrive", params={"wheels": 4}))


def test_params_come_from_spec_then_overrides():
    v = make_vehicle(VehicleSpec(type="diffdrive", params={"mass": 2.0, "lateral_friction": 0.3}), mass=4.0)
    assert isinstance(v, DiffDriveVehicle)
    assert v.params == RobotParams(mass=4.0, lateral_friction=0.3)
    assert make_vehicle(VehicleSpec(type="diffdrive")).params == RobotParams()
    assert v.action_dim == 2


def test_spawned_body_matches_the_world_robot():
    level = generate_level(5)
    params = RobotParams(mass=1.7, lateral_friction=0.4)
    with World() as world:
        world.load(level, params)
        cid, robot = world.client_id, world._robot_id
        want = (p.getDynamicsInfo(robot, -1, physicsClientId=cid), p.getAABB(robot, physicsClientId=cid))
        vehicle = DiffDriveVehicle({"mass": 1.7, "lateral_friction": 0.4})
        body = vehicle.spawn(cid, level.start)
        got = (p.getDynamicsInfo(body, -1, physicsClientId=cid), p.getAABB(body, physicsClientId=cid))
        assert got == want
        assert vehicle.pose() == world.robot_pose()
        assert vehicle.velocity() == world.robot_velocity() == (0.0, 0.0)
