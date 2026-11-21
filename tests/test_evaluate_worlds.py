"""scripts/evaluate_worlds.py on a tiny untrained model. Skipped when torch or SB3 is missing."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

import gymnasium as gym  # noqa: E402
from stable_baselines3 import PPO  # noqa: E402

import synthax  # noqa: E402,F401
from synthax.eval import model_metrics  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def test_writes_one_record_per_episode(tmp_path):
    (tmp_path / "m").mkdir()
    env = gym.make("Synthax-v0")
    PPO("MlpPolicy", env, n_steps=64, seed=0, device="cpu").save(tmp_path / "m" / "model")
    env.close()
    out = tmp_path / "worlds.json"
    cmd = [sys.executable, str(SCRIPTS / "evaluate_worlds.py"), "--model", str(tmp_path / "m" / "model.zip"),
           "--out", str(out), "--levels", "2", "--curve-levels", "1", "--workers", "2"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
    assert result.returncode == 0, result.stderr[-2000:]

    data = json.loads(out.read_text())
    assert data["name"] == "m" and data["levels"] == [30000, 30001] and data["curve_levels"] == [30000, 30000]
    worlds = [e["world"] for e in data["episodes"]]
    assert worlds == ["D"] * 2 + ["R"] * 2 + ["E"] * 2 + ["HRP"] * 2 + ["k=0.5", "k=1.5", "k=2.0", "k=2.5"]
    for e in data["episodes"]:
        assert e["param_seed"] == e["level_seed"]
        assert e["outcome"] in ("success", "collision", "timeout")
    assert data["hrp_effects"]["vibration_std"] > 0
    assert len(model_metrics(data)["curve"]) == 7
