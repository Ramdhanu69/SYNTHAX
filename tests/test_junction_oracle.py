"""JunctionOracle: stops at the line, gives way to cross traffic, and reaches the exit."""

import dataclasses

import pytest

from synthax.scene import ActorSpec, Behavior, VehicleSpec
from synthax.scene.scenarios import generate_junction
from synthax.sim.car_env import CarSceneEnv, JunctionSource, junction_config
from synthax.sim.junction_oracle import JunctionOracle
from synthax.sim.scene_env import FixedSceneSource
from synthax.sim.scene_world import EGO

STRAIGHT_SEED = 40000  # intent straight: the ego crosses the east-west lanes at x = -0.275


def run(env, oracle, seed=None):
    obs, info = env.reset(seed=0, options=None if seed is None else {"level_seed": seed})
    rows, done = [], False
    while not done:
        obs, _, terminated, truncated, info = env.step(oracle(obs))
        rows.append((oracle.phase, env.world.pose(EGO)))
        done = terminated or truncated
    return info, rows


@pytest.mark.parametrize("level", [0, 1, 2])
def test_reaches_the_exit_without_touching_anything(level):
    env = CarSceneEnv(JunctionSource(level), junction_config())
    oracle = JunctionOracle(env)
    try:
        for seed in range(40000, 40004):
            info, _ = run(env, oracle, seed)
            assert info["success"] and not info["collided"], (level, seed)
            assert info["actor_collisions"] == 0
    finally:
        env.close()


def test_stops_with_its_front_at_the_stop_line():
    assert generate_junction(STRAIGHT_SEED).metadata["intent"] == "straight"
    env = CarSceneEnv(JunctionSource(0), junction_config())
    try:
        info, rows = run(env, JunctionOracle(env), STRAIGHT_SEED)
        assert info["success"]
        # Without traffic it waits and goes in the same call, so take the first pose after the approach.
        stopped = next(pose for phase, pose in rows if phase != "approach")
        front = stopped.y + 0.25
        assert -0.8 - 0.15 < front <= -0.8  # the stop line is at y = -0.8
    finally:
        env.close()


def _with_crossing_bot(x, start_delay, speed=0.6):
    """The straight-intent junction with one bot driving east on the lane the ego crosses."""
    base = generate_junction(STRAIGHT_SEED, 0)
    bot = ActorSpec(
        id="bot1",
        vehicle=VehicleSpec("car"),
        pose=(x, 0.275, 0.0),
        behavior=Behavior(
            type="waypoints", points=((x, 0.275), (4.7, 0.275)), speed=speed,
            start_delay=start_delay, follow_gap=0.5, on_finish="despawn",
        ),
    )
    meta = {**base.metadata, "bots": {"bot1": {"from": "west", "to": "east", "turn": "straight"}}}
    return dataclasses.replace(base, actors=(bot,), metadata=meta)


def test_never_enters_while_a_car_stands_on_its_path():
    env = CarSceneEnv(FixedSceneSource(_with_crossing_bot(-0.3, start_delay=1000.0)), junction_config())
    try:
        info, rows = run(env, JunctionOracle(env))
        assert info["episode_steps"] == env.config.max_steps and not info["success"]
        assert not info["collided"]
        assert max(pose.y for _, pose in rows) + 0.25 < -0.8 + 0.01
    finally:
        env.close()


def test_waits_for_an_approaching_car_then_goes():
    # The bot reaches the ego's path at about 3 s, while the ego arrives at the line at about 4 s.
    env = CarSceneEnv(FixedSceneSource(_with_crossing_bot(-2.0, start_delay=0.5)), junction_config())
    try:
        oracle = JunctionOracle(env)
        info, rows = run(env, oracle)
        assert info["success"] and not info["collided"]
        assert info["min_clearance"] > 0.1
        go = next(i for i, (phase, _) in enumerate(rows) if phase == "go")
        assert go > next(i for i, (phase, _) in enumerate(rows) if phase == "wait")
    finally:
        env.close()


def test_goes_at_once_when_the_cross_traffic_has_passed():
    env = CarSceneEnv(FixedSceneSource(_with_crossing_bot(2.5, start_delay=0.0)), junction_config())
    try:
        info, rows = run(env, JunctionOracle(env))
        assert info["success"]
        assert sum(phase == "wait" for phase, _ in rows) <= 2
    finally:
        env.close()
