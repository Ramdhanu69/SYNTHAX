"""scripts/train_junction.py: a 2,048-step smoke run on 2 environments. Skipped without torch or SB3."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402

from synthax.sim.junction_env import JunctionEnv  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def test_smoke_run_writes_outputs_config_and_a_working_model(tmp_path):
    cmd = [sys.executable, str(SCRIPTS / "train_junction.py"), "--run-name", "smoke", "--runs-dir", str(tmp_path),
           "--n-envs", "2", "--eval-episodes", "2", "--checkpoint-freq", "1024", "--total-timesteps", "2048",
           "--traffic-levels", "1,2"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
    assert result.returncode == 0, result.stderr[-2000:]
    run = tmp_path / "smoke"
    for name in ("config.json", "model.zip", "vecnormalize.pkl", "best_model.zip", "best_vecnormalize.pkl",
                 "validation.csv", "train.log"):
        assert (run / name).is_file(), name
    assert (run / "checkpoints" / "model_2048_steps.zip").is_file()
    assert (run / "checkpoints" / "model_vecnormalize_2048_steps.pkl").is_file()
    assert any((run / "tb").rglob("events.out.tfevents.*"))

    config = json.loads((run / "config.json").read_text())
    train = config["train"]
    assert train["net_arch"] == [64, 64] and train["n_steps"] == 512 and train["batch_size"] == 256
    assert train["n_epochs"] == 10 and train["learning_rate"] == 3e-4 and train["lr_schedule"] == "linear"
    assert train["ent_coef"] == 0.0 and train["vec_normalize"] is True and train["traffic_levels"] == [1, 2]
    assert config["seeds"]["validation_levels"] == [50000, 50001]
    assert config["env"]["randomization"] is None and config["env"]["max_episode_seconds"] == 40.0
    assert config["env_id"] == "Synthax-Junction-v0" and config["commit"]
    for pkg in ("python", "torch", "stable-baselines3", "pybullet", "gymnasium", "numpy"):
        assert config["versions"][pkg]

    model = PPO.load(run / "best_model", device="cpu")
    env = JunctionEnv(1)
    obs, _ = env.reset(seed=0, options={"level_seed": 50000})
    action, _ = model.predict(obs, deterministic=True)
    assert env.action_space.contains(action)
    env.close()
