"""``sb3_export`` and scripts/export_model.py: numpy actions match SB3's deterministic ones.
Skipped without torch or stable-baselines3."""

import sys
from pathlib import Path

import gymnasium as gym
import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize  # noqa: E402

from synthax.models.numpy_mlp import load_mlp  # noqa: E402
from synthax.models.sb3_export import export_ppo  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import export_model  # noqa: E402


class Toy(gym.Env):
    observation_space = gym.spaces.Box(-5.0, 5.0, (5,), np.float32)
    action_space = gym.spaces.Box(np.array([-1.0, -0.5], np.float32), np.array([1.0, 0.5], np.float32))

    def reset(self, *, seed=None, options=None):
        return np.zeros(5, np.float32), {}

    def step(self, action):
        return np.zeros(5, np.float32), 0.0, True, False, {}


def tiny_ppo(path, activation):
    model = PPO("MlpPolicy", DummyVecEnv([Toy]), n_steps=16, batch_size=16, seed=0, device="cpu",
                policy_kwargs={"net_arch": [8, 6], "activation_fn": activation})
    with torch.no_grad():
        model.policy.action_net.weight.mul_(200.0)  # big enough that some actions hit the bounds
    model.save(path)
    return PPO.load(path, device="cpu")


def observations():
    return np.random.default_rng(1).uniform(-5, 5, size=(200, 5)).astype(np.float32)


@pytest.mark.parametrize("activation", [torch.nn.Tanh, torch.nn.ReLU])
def test_numpy_actions_match_sb3(tmp_path, activation):
    sb3 = tiny_ppo(tmp_path / "model.zip", activation)
    mlp = export_ppo(tmp_path / "model.zip", name="toy", env_id="Toy-v0")
    assert mlp.manifest["obs_norm"] is None and mlp.manifest["source"] == "sb3-ppo"
    clipped = 0
    for obs in observations():
        expected, _ = sb3.predict(obs, deterministic=True)
        got = mlp.act(obs)
        assert np.allclose(got, expected, atol=1e-5), (got, expected)
        clipped += bool(np.any(np.abs(expected) == Toy.action_space.high))
    assert clipped > 0


def test_vecnormalize_statistics_are_applied(tmp_path):
    sb3 = tiny_ppo(tmp_path / "model.zip", torch.nn.Tanh)
    norm = VecNormalize(DummyVecEnv([Toy]), norm_obs=True, clip_obs=2.0)
    rng = np.random.default_rng(2)
    norm.obs_rms.mean = rng.normal(size=5)
    norm.obs_rms.var = rng.uniform(0.5, 4.0, size=5)
    norm.save(str(tmp_path / "vecnormalize.pkl"))
    norm.training = False
    out = tmp_path / "out.npz"
    assert export_model.main([str(tmp_path / "model.zip"), "--out", str(out)]) == 0  # finds vecnormalize.pkl
    mlp = load_mlp(out)
    assert mlp.manifest["obs_norm"]["clip"] == 2.0
    for obs in observations():
        expected, _ = sb3.predict(norm.normalize_obs(obs), deterministic=True)
        assert np.allclose(mlp.act(obs), expected, atol=1e-5)
    no_stats = tmp_path / "plain.npz"
    assert export_model.main([str(tmp_path / "model.zip"), "--out", str(no_stats), "--no-vecnormalize"]) == 0
    assert load_mlp(no_stats).manifest["obs_norm"] is None


def test_the_script_refuses_bad_arguments(tmp_path):
    with pytest.raises(SystemExit):
        export_model.main([str(tmp_path / "missing.zip")])
    tiny_ppo(tmp_path / "m.zip", torch.nn.Tanh)
    with pytest.raises(SystemExit):
        export_model.main([str(tmp_path / "m.zip"), "--out", str(tmp_path / "m.pkl")])
