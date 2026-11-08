"""Force-mode actuation: mass and friction change motion, and the physics stays stable."""

import math

import numpy as np
import pybullet as p
import pytest

from synthax.engine import Level, Pose2D, RobotParams, World, generate_level

PHYSICS_HZ = 240


def open_floor() -> Level:
    """20 m arena with no obstacles, robot at the origin facing +x."""
    base = generate_level(seed=0, arena_size=20.0, n_obstacles=0)
    return Level(0, 20.0, base.walls, Pose2D(0.0, 0.0, 0.0), (9.0, 0.0))


def time_to_90_percent(robot: RobotParams, target: float = 1.0) -> float:
    with World() as world:
        world.load(open_floor(), robot)
        for i in range(10 * PHYSICS_HZ):
            world.drive_force(target, 0.0)
            world.step()
            if world.robot_velocity()[0] >= 0.9 * target:
                return (i + 1) / PHYSICS_HZ
    return math.inf


def stopping_distance(robot: RobotParams) -> float:
    """Distance covered after the command drops from 1 m/s to 0."""
    with World() as world:
        world.load(open_floor(), robot)
        for _ in range(3 * PHYSICS_HZ):
            world.drive_force(1.0, 0.0)
            world.step()
        x0 = world.robot_pose().x
        for _ in range(5 * PHYSICS_HZ):
            world.drive_force(0.0, 0.0)
            world.step()
        return world.robot_pose().x - x0


def test_robot_params_reject_invalid_values():
    with pytest.raises(ValueError):
        RobotParams(mass=0.0)
    with pytest.raises(ValueError):
        RobotParams(lateral_friction=-0.1)


def test_load_applies_robot_params_and_reset_keeps_them():
    robot = RobotParams(mass=2.5, lateral_friction=0.3)
    with World() as world:
        world.load(open_floor(), robot)
        world.reset()
        mass, friction = p.getDynamicsInfo(world._require_robot(), -1, physicsClientId=world.client_id)[:2]
    assert mass == pytest.approx(2.5)
    assert friction == pytest.approx(0.3)


def test_drive_force_tracks_commanded_speed_and_yaw_rate():
    with World() as world:
        world.load(open_floor())
        for _ in range(2 * PHYSICS_HZ):
            world.drive_force(0.8, 1.0)
            world.step()
        speed, yaw_rate = world.robot_velocity()
    assert speed == pytest.approx(0.8, abs=0.05)
    assert yaw_rate == pytest.approx(1.0, abs=0.05)


def test_mass_changes_time_to_reach_speed():
    light = time_to_90_percent(RobotParams(mass=1.0))
    heavy = time_to_90_percent(RobotParams(mass=5.0))
    assert math.isfinite(heavy)
    assert heavy >= 1.2 * light  # acceptance threshold: at least 20%


def test_friction_changes_stopping_distance():
    grippy = stopping_distance(RobotParams(lateral_friction=0.8))
    slippery = stopping_distance(RobotParams(lateral_friction=0.05))
    assert slippery >= 1.1 * grippy  # acceptance threshold: at least 10%


def test_random_driving_is_stable_across_parameter_bounds():
    """100 episodes, mass 0.2 to 5 kg, friction 0.1 to 1.5: no NaN, no escape, tilt under 5 degrees.

    Each episode holds 6 random commands for 1 s each, then drives full speed
    ahead for 4 s. Commands that change every control step cancel out and the
    robot barely moves, so they would never test wall contact.
    """
    rng = np.random.default_rng(0)
    corners = [(0.2, 0.1), (0.2, 1.5), (5.0, 0.1), (5.0, 1.5)]
    max_tilt = 0.0
    episodes_with_contact = 0
    with World(timestep=1.0 / PHYSICS_HZ) as world:
        for episode in range(100):
            if episode < len(corners):
                mass, friction = corners[episode]
            else:
                mass, friction = rng.uniform(0.2, 5.0), rng.uniform(0.1, 1.5)
            level = generate_level(seed=episode)
            world.load(level, RobotParams(mass=float(mass), lateral_friction=float(friction)))
            half = level.arena_size / 2.0
            commands = [(rng.uniform(-1.0, 1.0), rng.uniform(-6.667, 6.667)) for _ in range(6)] + [(1.0, 0.0)] * 4
            touched = False
            for speed, yaw_rate in commands:
                for _ in range(30):  # 1 s at the 30 Hz control rate
                    for _ in range(8):
                        world.drive_force(float(speed), float(yaw_rate))
                        world.step()
                    touched |= world.touching_walls()
                    position, orientation = p.getBasePositionAndOrientation(
                        world._require_robot(), physicsClientId=world.client_id
                    )
                    assert np.all(np.isfinite(position)) and np.all(np.isfinite(orientation))
                    assert abs(position[0]) < half and abs(position[1]) < half
                    cos_tilt = p.getMatrixFromQuaternion(orientation)[8]
                    max_tilt = max(max_tilt, math.degrees(math.acos(min(1.0, cos_tilt))))
            episodes_with_contact += touched
    assert max_tilt < 5.0
    assert episodes_with_contact >= 50  # the sweep must actually push against walls
