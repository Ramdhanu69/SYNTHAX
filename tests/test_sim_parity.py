"""SceneEnv reproduces the frozen SynthaxEnv exactly on scenes made from generated levels."""

import pickle
import subprocess
import sys
import warnings
from dataclasses import replace
from pathlib import Path

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

from synthax.env import EnvConfig, SynthaxEnv
from synthax.eval import world_config
from synthax.eval.worlds import HRP_EFFECTS
from synthax.oracle.policy import OraclePolicy
from synthax.scene import Bounds, EgoSpec, Goal, Scene, VehicleSpec
from synthax.sim import FixedSceneSource, LevelSceneSource, SceneEnv

ROOT = Path(__file__).resolve().parents[1]
LEVEL_SEEDS = [0, 1, 2, 3, 5, 17, 99]
WORLDS = {
    "D": world_config("D"),
    "R": world_config("R"),
    "HRP": world_config("HRP"),
    "R+hidden": replace(world_config("R"), hidden_effects=HRP_EFFECTS),
}
SHARED_INFO = ("level_seed", "success", "collided", "distance_to_goal", "episode_steps", "domain_params", "param_rejections")


def _actions(n=120, seed=12345):
    # Forward-biased, so some episodes end in a collision within 120 steps (8 of the 28 runs).
    return np.random.default_rng(seed).uniform(0.5, 1.0, (n, 2)).astype(np.float32)


def _assert_same(a, b):
    obs_a, *rest_a = a
    obs_b, *rest_b = b
    assert obs_a.dtype == obs_b.dtype and np.array_equal(obs_a, obs_b)
    info_a, info_b = rest_a[-1], rest_b[-1]
    assert rest_a[:-1] == rest_b[:-1]  # reward, terminated, truncated
    for key in SHARED_INFO:
        assert info_a[key] == info_b[key], key


@pytest.mark.parametrize("world", list(WORLDS))
@pytest.mark.parametrize("level_seed", LEVEL_SEEDS)
def test_step_for_step_parity(world, level_seed):
    config = WORLDS[world]
    ref, env = SynthaxEnv(config), SceneEnv(LevelSceneSource(config.arena_size, config.n_obstacles), config)
    try:
        options = {"level_seed": level_seed}
        _assert_same(ref.reset(seed=1000 + level_seed, options=options), env.reset(seed=1000 + level_seed, options=options))
        for action in _actions():
            a, b = ref.step(action), env.step(action)
            _assert_same(a, b)
            if a[2] or a[3]:  # continue the streams on the same level
                _assert_same(ref.reset(options=options), env.reset(options=options))
    finally:
        ref.close()
        env.close()


@pytest.mark.parametrize("world", ["D", "R+hidden"])
def test_parity_through_to_the_goal(world):
    """Oracle actions recorded on SynthaxEnv, replayed on SceneEnv: covers the success path."""
    config = WORLDS[world]
    ref, env = SynthaxEnv(config), SceneEnv(LevelSceneSource(), config)
    try:
        successes = 0
        for level_seed in (0, 1, 2):
            options = {"level_seed": level_seed}
            _assert_same(ref.reset(seed=7, options=options), env.reset(seed=7, options=options))
            oracle = OraclePolicy(ref)
            done = False
            while not done:
                action = oracle()
                a, b = ref.step(action), env.step(action)
                _assert_same(a, b)
                done = a[2] or a[3]
            successes += a[4]["success"]
        assert successes >= 1
    finally:
        ref.close()
        env.close()


def test_scene_file_from_the_converter_matches_its_level():
    ref, env = SynthaxEnv(), SceneEnv(ROOT / "scenes" / "level_seed_7.json")
    try:
        _assert_same(ref.reset(seed=3, options={"level_seed": 7}), env.reset(seed=3, options={"level_seed": 7}))
        for action in _actions(60):
            _assert_same(ref.step(action), env.step(action))
    finally:
        ref.close()
        env.close()


def _episode(env, seed):
    out = [env.reset(seed=seed)[0]]
    for action in _actions(50):
        obs, reward, terminated, truncated, _ = env.step(action)
        out.append(np.append(obs, reward))
        if terminated or truncated:
            break
    return out


def test_reset_with_the_same_seed_repeats_the_episode():
    env = SceneEnv(LevelSceneSource(), WORLDS["R+hidden"])
    try:
        first, second = _episode(env, 11), _episode(env, 11)
        assert len(first) == len(second) and all(np.array_equal(x, y) for x, y in zip(first, second))
    finally:
        env.close()


def test_spaces_equal_synthax_env():
    for config in WORLDS.values():
        ref, env = SynthaxEnv(config), SceneEnv(LevelSceneSource(), config)
        assert env.action_space == ref.action_space
        assert env.observation_space == ref.observation_space
        ref.close()
        env.close()


def test_check_env_passes_without_warnings():
    e = gym.make("Synthax-Scene-v0", scene_source=LevelSceneSource(), config=world_config("R"))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            check_env(e.unwrapped)
    finally:
        e.close()


def test_unimplemented_ego_vehicle_is_rejected():
    scene = Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(VehicleSpec("pedestrian"), (0.0, 0.0, 0.0), Goal((4.0, 0.0), 0.4)),
    )
    with pytest.raises(NotImplementedError, match="'pedestrian' is not implemented yet"):
        SceneEnv(scene)
    with pytest.raises(TypeError, match="scene_source"):
        SceneEnv(42)


_CHILD = """
import pickle, sys
import numpy as np
from synthax.env import SynthaxEnv
from synthax.sim import SceneEnv
source, config = pickle.loads(sys.stdin.buffer.read())
out = []
for env in (SceneEnv(source, config), SynthaxEnv(config)):
    obs, _ = env.reset(seed=4, options={"level_seed": 5})
    for _ in range(10):
        obs, *_ = env.step(np.array([0.8, 0.6], dtype=np.float32))
    out.append(obs)
    env.close()
sys.stdout.buffer.write(pickle.dumps(out))
"""


def test_configs_survive_a_spawn_style_round_trip():
    config = WORLDS["R+hidden"]
    payload = pickle.dumps((LevelSceneSource(), config))
    child = subprocess.run([sys.executable, "-c", _CHILD], input=payload, capture_output=True, check=True)
    scene_obs, synthax_obs = pickle.loads(child.stdout)
    for env, got in ((SceneEnv(LevelSceneSource(), config), scene_obs), (SynthaxEnv(config), synthax_obs)):
        obs, _ = env.reset(seed=4, options={"level_seed": 5})
        for _ in range(10):
            obs, *_ = env.step(np.array([0.8, 0.6], dtype=np.float32))
        env.close()
        assert np.array_equal(obs, got)
    assert np.array_equal(scene_obs, synthax_obs)
    pickle.loads(pickle.dumps(FixedSceneSource(LevelSceneSource().scene(3))))
