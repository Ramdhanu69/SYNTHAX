"""SceneOracle against OraclePolicy on level scenes, and on a hand-made scene."""

from pathlib import Path

import numpy as np
import pytest

from synthax.engine import generate_level
from synthax.env import EnvConfig, SynthaxEnv
from synthax.oracle.policy import OraclePolicy, plan_path
from synthax.scene import load_scene
from synthax.scene.convert import level_to_scene
from synthax.sim import LevelSceneSource, SceneEnv
from synthax.sim.oracle import SceneOracle, plan_scene_path

ROOT = Path(__file__).resolve().parents[1]


def _drive(env, oracle, seed):
    obs, info = env.reset(seed=seed, options={"level_seed": seed})
    while True:
        obs, _, terminated, truncated, info = env.step(oracle(obs))
        if terminated or truncated:
            return info["success"], info["collided"], info["episode_steps"]


def test_scene_oracle_matches_oracle_policy_on_levels_0_to_29():
    ref, env = SynthaxEnv(EnvConfig()), SceneEnv(LevelSceneSource(), EnvConfig())
    ref_oracle, oracle = OraclePolicy(ref), SceneOracle(env)
    for seed in range(30):
        assert _drive(ref, ref_oracle, seed) == _drive(env, oracle, seed), seed
    ref.close()
    env.close()


@pytest.mark.parametrize("seed", [0, 7, 23])
def test_planned_paths_equal(seed):
    level = generate_level(seed)
    assert np.array_equal(plan_path(level), plan_scene_path(level_to_scene(level)))


def test_scene_oracle_reaches_the_goal_of_a_fixed_scene_twice():
    env = SceneEnv(load_scene(ROOT / "scenes" / "two_rooms.json"))
    oracle = SceneOracle(env)
    for seed in (0, 1):
        success, collided, _ = _drive(env, oracle, seed)
        assert success and not collided
    env.close()
