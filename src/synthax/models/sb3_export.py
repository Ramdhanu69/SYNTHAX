"""Convert a Stable-Baselines3 PPO ``MlpPolicy`` (.zip) into a ``NumpyMLP`` (.npz).

torch and stable-baselines3 are imported only inside ``export_ppo``. The policy network
(``mlp_extractor.policy_net`` then ``action_net``) is copied; the value network is not
needed to act. Observation statistics come from a VecNormalize file when given and its
``norm_obs`` is on: ``std = sqrt(var + epsilon)`` and ``clip = clip_obs``, as SB3 applies
them. Both files are pickles, so export only models you trust; the result has none.
"""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np

from .adapter import ModelError, now_iso
from .numpy_mlp import NumpyMLP


def export_ppo(
    model_path: str | Path,
    vecnormalize_path: str | Path | None = None,
    name: str | None = None,
    env_id: str = "Synthax-Junction-v0",
) -> NumpyMLP:
    try:
        from stable_baselines3 import PPO
        from stable_baselines3.common.torch_layers import FlattenExtractor
        from torch import nn
    except ImportError as e:
        raise ModelError(f"exporting needs torch and stable-baselines3 (pip install -e .[train]); {e}") from e
    model = PPO.load(str(model_path), device="cpu")
    policy = model.policy
    obs_space, act_space = model.observation_space, model.action_space
    if len(obs_space.shape or ()) != 1 or act_space.__class__.__name__ != "Box" or len(act_space.shape) != 1:
        raise ModelError("export: only flat Box observations and Box actions are supported")
    if getattr(policy, "squash_output", False) or not isinstance(policy.features_extractor, FlattenExtractor):
        raise ModelError("export: only the default MlpPolicy (flatten features, no squashing) is supported")
    activation = {nn.Tanh: "tanh", nn.ReLU: "relu"}.get(policy.activation_fn)
    if activation is None:
        raise ModelError(f"export: activation {policy.activation_fn.__name__} is not tanh or relu")
    linears = [m for m in policy.mlp_extractor.policy_net if isinstance(m, nn.Linear)] + [policy.action_net]
    layers = [(m.weight.detach().double().numpy().T.copy(), m.bias.detach().double().numpy().copy()) for m in linears]

    obs_norm = None
    if vecnormalize_path is not None:
        with open(vecnormalize_path, "rb") as f:
            stats = pickle.load(f)  # noqa: S301  (a local file the user chose, never an upload)
        if stats.norm_obs:
            rms = stats.obs_rms
            obs_norm = {
                "mean": np.asarray(rms.mean, dtype=np.float64).tolist(),
                "std": np.sqrt(np.asarray(rms.var, dtype=np.float64) + stats.epsilon).tolist(),
                "clip": float(stats.clip_obs),
            }
    manifest = {
        "name": (name or Path(model_path).stem)[:100],
        "env_id": env_id,
        "obs_dim": int(obs_space.shape[0]),
        "action_dim": int(act_space.shape[0]),
        "action_low": np.asarray(act_space.low, dtype=np.float64).tolist(),
        "action_high": np.asarray(act_space.high, dtype=np.float64).tolist(),
        "obs_norm": obs_norm,
        "created": now_iso(),
        "source": "sb3-ppo",
    }
    return NumpyMLP(manifest, layers, activation)
