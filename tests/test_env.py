"""Gymnasium environment: API contract, determinism, termination and spaces."""

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

import synthax  # noqa: F401  (registers Synthax-v0)
from synthax.env import EnvConfig, SynthaxEnv
from synthax.oracle import OraclePolicy


@pytest.fixture
def env():
    e = SynthaxEnv()
    yield e
    e.close()


def rollout(env, seed, actions):
    obs, _ = env.reset(seed=seed)
    trace = [obs]
    rewards = []
    for a in actions:
        obs, r, terminated, truncated, _ = env.step(a)
        trace.append(obs)
        rewards.append(r)
        if terminated or truncated:
            break
    return np.array(trace), np.array(rewards)


def test_check_env_passes_without_warnings():
    import warnings

    e = gym.make("Synthax-v0")  # via the registry, so the env has a spec
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            check_env(e.unwrapped)
    finally:
        e.close()


def test_registered_as_synthax_v0():
    e = gym.make("Synthax-v0")
    try:
        assert isinstance(e.unwrapped, SynthaxEnv)
    finally:
        e.close()


def test_same_seed_and_actions_reproduce_trajectory(env):
    rng = np.random.default_rng(0)
    actions = rng.uniform(-1, 1, size=(60, 2)).astype(np.float32)
    obs_a, rew_a = rollout(env, 5, actions)
    obs_b, rew_b = rollout(env, 5, actions)
    assert np.array_equal(obs_a, obs_b)
    assert np.array_equal(rew_a, rew_b)


def test_same_env_seed_gives_same_level_sequence():
    def level_seeds(seed):
        e = SynthaxEnv()
        try:
            _, first = e.reset(seed=seed)
            seeds = [first["level_seed"]]
            for _ in range(3):
                seeds.append(e.reset()[1]["level_seed"])
            return seeds
        finally:
            e.close()

    assert level_seeds(11) == level_seeds(11)
    assert level_seeds(11) != level_seeds(12)


def test_level_seed_option_is_honored(env):
    _, info = env.reset(seed=1, options={"level_seed": 42})
    assert info["level_seed"] == 42
    start = env.level.start
    env.reset(options={"level_seed": 42})
    assert env.level.start == start


def test_driving_into_a_wall_terminates_without_success(env):
    env.reset(seed=0, options={"level_seed": 0})
    # Spin in place to face the left boundary wall (start is 1 m from it), then drive straight at it.
    for _ in range(300):
        _, _, terminated, truncated, info = env.step(np.array([-1.0, 1.0], dtype=np.float32))
        if terminated or truncated:
            break
    for _ in range(300):
        if terminated or truncated:
            break
        _, reward, terminated, truncated, info = env.step(np.array([1.0, 1.0], dtype=np.float32))
    assert terminated and not truncated
    assert info["collided"] and not info["success"]
    assert reward < 0


def test_zero_actions_run_to_truncation(env):
    env.reset(seed=0)
    steps = 0
    terminated = truncated = False
    while not (terminated or truncated):
        _, _, terminated, truncated, info = env.step(np.zeros(2, dtype=np.float32))
        steps += 1
    assert truncated and not terminated
    assert steps == 900  # 30 s at 30 Hz
    assert info["episode_steps"] == 900


def test_observations_stay_inside_space(env):
    rng = np.random.default_rng(1)
    obs, _ = env.reset(seed=3)
    assert env.observation_space.contains(obs)
    for _ in range(200):
        obs, _, terminated, truncated, _ = env.step(rng.uniform(-1, 1, 2).astype(np.float32))
        assert env.observation_space.contains(obs)
        if terminated or truncated:
            obs, _ = env.reset()
            assert env.observation_space.contains(obs)


@pytest.mark.parametrize("level_seed", [0, 1, 2])
def test_oracle_reaches_the_goal(env, level_seed):
    oracle = OraclePolicy(env)
    obs, _ = env.reset(seed=0, options={"level_seed": level_seed})
    total = 0.0
    terminated = truncated = False
    while not (terminated or truncated):
        obs, reward, terminated, truncated, info = env.step(oracle(obs))
        total += reward
    assert info["success"] and not info["collided"]
    assert total > 0


def test_physics_must_be_whole_multiple_of_control_rate():
    with pytest.raises(ValueError):
        EnvConfig(physics_hz=240, control_hz=50)
