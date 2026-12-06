"""``synthax.models.builtin``: the oracle, random and zero models on real environments."""

import numpy as np
import pytest

from synthax.env import EnvConfig
from synthax.models.adapter import ModelError
from synthax.models.builtin import BUILTINS, oracle_problem
from synthax.scene.convert import level_to_scene
from synthax.engine import generate_level
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.scene_env import FixedSceneSource, SceneEnv


@pytest.fixture(scope="module")
def junction():
    env = JunctionEnv(0)
    yield env
    env.close()


def run(env, model, seed, steps=None):
    obs, info = env.reset(seed=seed, options={"level_seed": seed})
    model.reset()
    actions, done = [], False
    while not done and (steps is None or len(actions) < steps):
        action = model(obs)
        actions.append(action)
        obs, _, terminated, truncated, info = env.step(action)
        done = terminated or truncated
    return info, np.array(actions)


def test_the_oracle_reaches_the_goal_on_an_empty_junction(junction):
    junction.reset(seed=3, options={"level_seed": 3})  # the oracle reads the scene, which exists after a reset
    model = BUILTINS["oracle"](junction, 3)
    info, actions = run(junction, model, 3)
    assert info["success"] and actions.shape[1] == 2
    again, actions2 = run(junction, model, 3)  # reset makes a fresh oracle: the same episode
    assert again["success"] and np.array_equal(actions, actions2)


def test_random_is_seeded_and_in_bounds(junction):
    a = run(junction, BUILTINS["random"](junction, 7), 1, steps=30)[1]
    model = BUILTINS["random"](junction, 7)
    b = run(junction, model, 1, steps=30)[1]
    c = run(junction, model, 1, steps=30)[1]  # reset replays the same sequence
    assert np.array_equal(a, b) and np.array_equal(b, c)
    assert not np.array_equal(a, run(junction, BUILTINS["random"](junction, 8), 1, steps=30)[1])
    assert a.min() >= -1.0 and a.max() <= 1.0 and a.std() > 0.1


def test_zero_does_nothing(junction):
    info, actions = run(junction, BUILTINS["zero"](junction, 0), 2, steps=20)
    assert not actions.any() and info["distance_to_goal"] > 1.0


def test_the_oracle_refuses_a_scene_without_a_car_route():
    env = SceneEnv(FixedSceneSource(level_to_scene(generate_level(0))), EnvConfig())
    env.reset(seed=0)
    try:
        assert "ego_route" in oracle_problem(env)
        with pytest.raises(ModelError, match="ego_route"):
            BUILTINS["oracle"](env, 0)
        assert BUILTINS["zero"](env, 0).action_dim == env.action_space.shape[0]
    finally:
        env.close()
    assert set(BUILTINS) == {"oracle", "random", "zero", "path"}
    assert all(cls.metadata["source"] == "builtin" for cls in BUILTINS.values())
