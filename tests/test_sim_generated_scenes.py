"""The lane-change and parking-lot scenes run in ``CarSceneEnv``; parked cars stay put."""

import math

import numpy as np

from synthax.scene.scenarios.lane_change import generate_lane_change
from synthax.scene.scenarios.parking_lot import generate_parking_lot
from synthax.sim.car_env import CarSceneEnv

STEPS = 300


def run(scene):
    """Poses of every actor before and after STEPS control steps of the ego standing still."""
    env = CarSceneEnv(scene)
    try:
        env.reset(seed=0)
        before = {a.id: env.world.pose(a.id) for a in scene.actors}
        for _ in range(STEPS):
            _, _, terminated, truncated, info = env.step(np.zeros(2, dtype=np.float32))
            assert not terminated and not truncated, info
        after = {a.id: env.world.pose(a.id) for a in scene.actors}
    finally:
        env.close()
    return before, after


def test_parking_lot_runs_and_parked_cars_do_not_move():
    before, after = run(generate_parking_lot(seed=3))
    for aid, b in before.items():
        a = after[aid]
        assert math.hypot(a.x - b.x, a.y - b.y) < 1e-3, aid
        assert abs(a.yaw - b.yaw) < 1e-3, aid


def test_lane_change_runs_and_slow_cars_drive_down_their_lane():
    before, after = run(generate_lane_change(seed=3))
    for aid, b in before.items():
        a = after[aid]
        assert a.x - b.x > 1.0, aid
        assert abs(a.y - b.y) < 0.15, aid
