"""Phase 1 engine tests: determinism, geometry, raycasts and reset."""

import math

import numpy as np
import pytest

from synthax.engine import Box, Level, Pose2D, World, generate_level


def empty_arena(size: float = 10.0) -> Level:
    """Boundary walls only, robot at the origin facing +x."""
    base = generate_level(seed=0, arena_size=size, n_obstacles=0)
    return Level(
        seed=0,
        arena_size=size,
        walls=base.walls,
        start=Pose2D(0.0, 0.0, 0.0),
        goal=(size / 2 - 1.0, 0.0),
    )


def test_level_generation_is_deterministic():
    a = generate_level(seed=42)
    b = generate_level(seed=42)
    assert a == b


def test_different_seeds_give_different_levels():
    assert generate_level(seed=1) != generate_level(seed=2)


def test_obstacles_respect_start_and_goal_clearance():
    for seed in range(20):
        level = generate_level(seed=seed)
        interior = level.walls[4:]  # first four entries are the boundary
        for box in interior:
            assert box.distance_from(level.start.x, level.start.y) >= 1.0
            assert box.distance_from(*level.goal) >= 1.0


def test_boundary_keeps_obstacles_inside_arena():
    level = generate_level(seed=7, arena_size=10.0)
    half = 5.0
    for box in level.walls[4:]:
        assert box.cx - box.hx >= -half
        assert box.cx + box.hx <= half
        assert box.cy - box.hy >= -half
        assert box.cy + box.hy <= half


def test_forward_raycast_hits_far_wall():
    level = empty_arena(size=10.0)
    with World() as world:
        world.load(level)
        distance = world.raycast(num_beams=1, max_range=20.0)[0]
    # Inner face of the right wall is at x = 5.0; distance is measured from the centre.
    assert distance == pytest.approx(5.0, abs=0.02)


def test_raycast_clips_to_max_range():
    level = empty_arena(size=10.0)
    with World() as world:
        world.load(level)
        distance = world.raycast(num_beams=1, max_range=2.0)[0]
    assert distance == pytest.approx(2.0)


def test_raycast_returns_one_value_per_beam():
    level = empty_arena()
    with World() as world:
        world.load(level)
        distances = world.raycast(num_beams=16, max_range=10.0)
    assert distances.shape == (16,)
    assert np.all(distances <= 10.0 + 1e-9)


def test_drive_moves_robot_forward():
    level = empty_arena(size=20.0)
    with World() as world:
        world.load(level)
        for _ in range(240):  # one simulated second
            world.drive(speed=1.0, turn_rate=0.0)
            world.step()
        pose = world.robot_pose()
    assert pose.x == pytest.approx(1.0, abs=0.1)
    assert abs(pose.y) < 0.05


def test_rollouts_are_reproducible():
    level = generate_level(seed=3)

    def rollout() -> Pose2D:
        with World() as world:
            world.load(level)
            for i in range(300):
                world.drive(speed=0.5, turn_rate=0.3 * math.sin(i / 20.0))
                world.step()
            return world.robot_pose()

    assert rollout() == rollout()


def test_reset_returns_robot_to_start():
    level = generate_level(seed=5)
    with World() as world:
        world.load(level)
        for _ in range(100):
            world.drive(speed=0.5, turn_rate=0.0)
            world.step()
        assert world.robot_pose() != level.start
        world.reset()
        pose = world.robot_pose()
    assert pose.x == pytest.approx(level.start.x, abs=1e-6)
    assert pose.y == pytest.approx(level.start.y, abs=1e-6)


def test_closed_world_rejects_use():
    world = World()
    world.close()
    with pytest.raises(RuntimeError):
        world.step()


def test_box_distance():
    box = Box(0.0, 0.0, 1.0, 1.0)
    assert box.distance_from(0.0, 0.0) == 0.0
    assert box.distance_from(2.0, 0.0) == pytest.approx(1.0)
    assert box.distance_from(2.0, 2.0) == pytest.approx(math.sqrt(2.0))
