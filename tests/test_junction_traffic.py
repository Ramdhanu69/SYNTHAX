"""Traffic bots on the junction: car commands, following, the zone rule, despawn, and CarSceneEnv."""

import itertools

import numpy as np
import pybullet as p
import pytest

from synthax.scene import Bounds, EgoSpec, Goal, Scene, VehicleSpec
from synthax.scene.scenarios import generate_junction
from synthax.sim import SceneWorld
from synthax.sim.actors.traffic import SpeedController, Track, TrafficCar
from synthax.sim.car_env import CarSceneEnv, JunctionSource, junction_config
from synthax.sim.scene_env import FixedSceneSource
from synthax.sim.scene_world import EGO

PARK = np.array([0.0, -1.0], dtype=np.float32)  # the ego brakes at its start pose


def test_speed_controller_replays_the_car_target_speed():
    scene = Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(VehicleSpec("car"), (-4.0, 0.0, 0.0), Goal((4.0, 0.0), 0.4)),
    )
    controller = SpeedController(30)
    with SceneWorld() as sw:
        sw.load(scene)
        for wanted in [1.0] * 20 + [0.3] * 10 + [1.5] * 30 + [0.0] * 15:
            command = (0.0, controller.throttle(wanted))
            for _ in range(8):
                sw.actuate(EGO, command)
                sw.step()
            assert sw.ego.target_speed == pytest.approx(controller.target, abs=1e-9)
        assert controller.target == 0.0


def test_track_projection_and_zone_span():
    track = Track([(0.0, -3.0), (0.0, 3.0)])
    assert track.length == pytest.approx(6.0)
    s, d = track.project(0.1, 0.0)
    assert s == pytest.approx(3.0) and d == pytest.approx(0.1)
    assert track.at(1.0)[:2] == pytest.approx((0.0, -2.0)) and track.at(1.0)[2] == pytest.approx(np.pi / 2)
    assert track.zone_span(0.8) == pytest.approx((2.2, 3.8), abs=0.05)  # one densify step
    assert Track([(2.0, 2.0), (3.0, 3.0)]).zone_span(0.8) is None


def _bot_gaps(env):
    """Closest-points distance between every pair of active bots."""
    cid = env.world.client_id
    active = [v for v in env.world.vehicles if v != EGO and v not in env.world.despawned]
    gaps = []
    for a, b in itertools.combinations(active, 2):
        points = p.getClosestPoints(env.world.vehicles[a].body, env.world.vehicles[b].body, 1.0, physicsClientId=cid)
        gaps.append(min((pt[8] for pt in points), default=1.0))
    return gaps


@pytest.mark.parametrize("level", [1, 2])
def test_bots_never_collide_keep_a_gap_and_all_despawn(level):
    env = CarSceneEnv(JunctionSource(level), junction_config())
    try:
        for seed in range(40000, 40006):
            env.reset(seed=0, options={"level_seed": seed})
            assert all(isinstance(a, TrafficCar) for a in env.actors)
            smallest, done = 1.0, False
            while not done:
                _, _, terminated, truncated, info = env.step(PARK)
                smallest = min([smallest] + _bot_gaps(env))
                done = terminated or truncated
            assert info["actor_collisions"] == 0, seed
            assert not info["collided"], seed
            assert smallest > 0.0, seed
            assert env.world.despawned == {a.id for a in env.actors}, seed
    finally:
        env.close()


def test_despawned_bots_leave_the_lidar_clear():
    seed = 40001
    empty = CarSceneEnv(FixedSceneSource(generate_junction(seed, 0)), junction_config())
    busy = CarSceneEnv(JunctionSource(2), junction_config())
    try:
        empty.reset(seed=0)
        clear = empty.world.raycast(EGO, 16, 6.0)
        busy.reset(seed=0, options={"level_seed": seed})
        done = False
        while not done:
            _, _, terminated, truncated, _ = busy.step(PARK)
            done = terminated or truncated
        assert busy.world.despawned
        distances, hits = busy.world.raycast(EGO, 16, 6.0)
        assert np.allclose(distances, clear[0], atol=1e-4)
        assert {busy.world.body_name(int(h)) for h in hits if h >= 0} <= {o.id for o in busy.scene.static_obstacles()}
    finally:
        empty.close()
        busy.close()


def test_car_scene_env_drives_the_car_and_reports_clearance():
    env = CarSceneEnv(JunctionSource((1, 2)), junction_config())
    try:
        _, info = env.reset(seed=3, options={"level_seed": 40003})
        assert env.scene.metadata["traffic_level"] == 2  # level seeds cycle the levels: 40003 % 2 -> second
        assert 0.0 < info["min_clearance"] <= 6.0
        start = env.world.pose(EGO)
        for _ in range(30):
            _, _, _, _, info = env.step(np.array([0.0, 1.0], dtype=np.float32))
        assert env.world.pose(EGO).y > start.y + 0.5  # heading north, full throttle for 1 s
        assert env.world.ego.target_speed == pytest.approx(1.5)
        assert env.config.max_steps == 1200
    finally:
        env.close()


def test_speed_scale_comes_from_the_wheel_radius():
    env = CarSceneEnv(JunctionSource(0), junction_config())
    try:
        env.reset(seed=0, options={"level_seed": 40000, "params": {"wheel_radius": 0.055}})
        assert env.world.ego.params.speed_scale == pytest.approx(1.1)
        assert env.world.ego.params.mass == env._params.mass
    finally:
        env.close()


def test_car_scene_env_rejects_a_diffdrive_ego():
    scene = Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(VehicleSpec("diffdrive"), (0.0, 0.0, 0.0), Goal((4.0, 0.0), 0.4)),
    )
    with pytest.raises(ValueError, match="car ego"):
        CarSceneEnv(scene)
