"""scripts/evaluate_junction.py with a tiny untrained policy and the oracle. Skipped without torch or SB3."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize  # noqa: E402

from synthax.sim.junction_env import JunctionEnv  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def evaluate(*args):
    cmd = [sys.executable, str(SCRIPTS / "evaluate_junction.py"), "--start-seed", "40000", "--levels", "2", "--workers", "2", *args]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=55)
    assert result.returncode == 0, result.stderr[-2000:]


def test_random_policy_gets_one_record_per_episode_in_every_world(tmp_path):
    (tmp_path / "m").mkdir()
    env = DummyVecEnv([lambda: JunctionEnv(0)])
    PPO("MlpPolicy", env, n_steps=64, seed=0, device="cpu").save(tmp_path / "m" / "model")
    VecNormalize(env, norm_obs=False, norm_reward=True).save(str(tmp_path / "m" / "vecnormalize.pkl"))
    env.close()
    out = tmp_path / "eval.json"
    evaluate("--model", str(tmp_path / "m" / "model.zip"), "--vecnormalize", str(tmp_path / "m" / "vecnormalize.pkl"),
             "--out", str(out))

    data = json.loads(out.read_text())
    assert data["name"] == "m" and data["levels"] == [40000, 40001]
    assert [e["world"] for e in data["episodes"]] == ["D", "D", "R", "R", "E", "E", "T+", "T+"]
    for e in data["episodes"]:
        assert e["param_seed"] == e["level_seed"]
        assert e["outcome"] in ("success", "collision", "timeout")
        assert e["intent"] in ("straight", "left", "right")
        assert e["traffic_level"] == (3 if e["world"] == "T+" else e["level_seed"] % 3)
    assert data["world_settings"]["E"] == {"traffic_levels": [0, 1, 2], "scale_k": 3.0}
    text = out.with_suffix(".md").read_text(encoding="utf-8")
    assert "## By world" in text and "## World T+ by intent and traffic level" in text and "Wilson" in text


def test_oracle_reference(tmp_path):
    out = tmp_path / "oracle.json"
    evaluate("--model", "oracle", "--worlds", "D,T+", "--out", str(out))
    data = json.loads(out.read_text())
    assert data["name"] == "oracle" and data["worlds"] == ["D", "T+"]
    assert all(e["outcome"] == "success" for e in data["episodes"])
