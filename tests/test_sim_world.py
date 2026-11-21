"""SceneWorld against the frozen World, and its scene-only features."""

import math

import numpy as np
import pybullet as p
import pytest

from synthax.engine import RobotParams, World, generate_level
from synthax.scene import ActorSpec, Behavior, Bounds, EgoSpec, Goal, Obstacle, Scene, VehicleSpec
from synthax.scene.convert import level_to_scene
from synthax.sim.scene_world import SceneWorld


def _scene(obstacles=(), actors=(), ego_type="diffdrive"):
    return Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(VehicleSpec(ego_type), (0.0, 0.0, 0.0), Goal((4.0, 0.0), 0.4)),
        obstacles=tuple(obstacles),
        actors=tuple(actors),
    )


def _actor(aid, x, y, yaw=0.0):
    return ActorSpec(aid, VehicleSpec("diffdrive"), (x, y, yaw), Behavior("stationary"))


@pytest.mark.parametrize("seed", [0, 7, 42])
def test_bodies_raycast_and_motion_match_world(seed):
    level = generate_level(seed)
    params = RobotParams(mass=0.8, lateral_friction=1.1)
    with World() as world, SceneWorld() as sw:
        world.load(level, params)
        sw.load(level_to_scene(level), mass=0.8, lateral_friction=1.1)
        n = p.getNumBodies(physicsClientId=world.client_id)
        assert n == p.getNumBodies(physicsClientId=sw.client_id)
        for b in range(n):
            assert p.getAABB(b, physicsClientId=world.client_id) == p.getAABB(b, physicsClientId=sw.client_id)
        assert sw.ego.body == world._robot_id
        for step in range(31):
            if step in (0, 30):
                want = world.raycast(16, 6.0)
                got, hits = sw.raycast("ego", 16, 6.0)
                assert np.array_equal(got, want)
                assert all(sw.body_name(h) is not None for h in hits[hits >= 0])
                assert sw.pose("ego") == world.robot_pose()
                assert sw.velocity("ego") == world.robot_velocity()
            for _ in range(8):
                turn = 2.0 * math.sin(step / 5.0)
                world.drive_force(1.0, turn)
                sw.actuate("ego", (1.0, turn))
                world.push(0.3, -0.2)
                sw.push("ego", 0.3, -0.2)
                world.step()
                sw.step()
                assert bool(sw.contacts("ego")[0]) == world.touching_walls()


def test_rotated_box_and_cylinder_are_hit_at_the_right_distance():
    scene = _scene(
        obstacles=[
            Obstacle("pole", "cylinder", (3.0, 0.0), radius=0.5),
            # Rotated by 30 deg, centred 3 m away at 120 deg: its long face (hy = 0.4) faces the origin.
            Obstacle(
                "crate",
                "box",
                (3.0 * math.cos(2 * math.pi / 3), 3.0 * math.sin(2 * math.pi / 3)),
                half_extents=(0.6, 0.4),
                yaw=math.pi / 6,
            ),
        ]
    )
    with SceneWorld() as sw:
        sw.load(scene)
        d, hits = sw.raycast("ego", 4, 6.0, fov=3.0 * math.pi / 2.0)  # beams at -135, -45, 45, 135 deg
        d1, h1 = sw.raycast("ego", 1, 6.0)  # straight ahead
        assert d1[0] == pytest.approx(2.5, abs=1e-6)
        assert sw.body_name(h1[0]) == "pole"
        p.resetBasePositionAndOrientation(
            sw.ego.body, [0, 0, 0.05], p.getQuaternionFromEuler([0, 0, 2 * math.pi / 3]), physicsClientId=sw.client_id
        )
        d2, h2 = sw.raycast("ego", 1, 6.0)
        assert d2[0] == pytest.approx(3.0 - 0.4, abs=1e-6)
        assert sw.body_name(h2[0]) == "crate"
        assert sw.body_name(-1) is None and len(d) == len(hits) == 4


def test_contacts_report_static_bodies_and_vehicles_separately():
    scene = _scene(obstacles=[Obstacle("block", "box", (0.8, 0.0), half_extents=(0.3, 1.0))], actors=[_actor("a1", 0.0, 0.6)])
    with SceneWorld() as sw:
        sw.load(scene)
        seen, seen_by_actor = set(), set()
        for _ in range(240):
            sw.actuate("ego", (1.0, 0.0))
            sw.push("a1", 0.0, -3.0)  # the ground is frictionless, so this slides the actor onto the ego
            sw.step()
            static, vehicles = sw.contacts("ego")
            seen.update(static)
            seen.update(vehicles)
            seen_by_actor.update(sw.contacts("a1")[1])
        assert seen == {"block", "a1"}
        assert seen_by_actor == {"ego"}


def test_actors_spawn_after_the_ego_and_snapshot_and_reset():
    scene = _scene(actors=[_actor("a1", 2.0, 2.0, 1.0), _actor("a2", -2.0, 2.0)])
    with SceneWorld() as sw:
        sw.load(scene)
        assert list(sw.vehicles) == ["ego", "a1", "a2"]
        assert sw.vehicles["a1"].body == sw.ego.body + 1
        start = sw.snapshot()
        assert start["a1"][:2] == pytest.approx((2.0, 2.0)) and start["a1"][2] == pytest.approx(1.0)
        for _ in range(60):
            sw.actuate("ego", (1.0, 0.5))
            sw.step()
        assert sw.snapshot()["ego"] != start["ego"]
        sw.reset()
        assert sw.snapshot() == start


def test_unimplemented_vehicle_and_reserved_id_are_rejected():
    with SceneWorld() as sw:
        with pytest.raises(NotImplementedError, match="'pedestrian' is not implemented yet"):
            sw.load(_scene(ego_type="pedestrian"))
        with pytest.raises(ValueError, match="reserved"):
            sw.load(_scene(actors=[_actor("ego", 2.0, 2.0)]))
