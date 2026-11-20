"""Tests for scripts/train.py and scripts/evaluate_policy.py. Skipped when torch or SB3 is missing."""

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

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from evaluate_policy import wilson  # noqa: E402


def train(runs_dir: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS / "train.py"), "--run-name", name, "--runs-dir", str(runs_dir),
           "--n-envs", "2", "--eval-episodes", "2", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=55)


def evaluate(model: Path, *args: str) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPTS / "evaluate_policy.py"), "--model", str(model), "--seeds", "3", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=55)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory) -> Path:
    runs = tmp_path_factory.mktemp("runs")
    result = train(runs, "smoke", "--total-timesteps", "2048")
    assert result.returncode == 0, result.stderr[-2000:]
    return runs / "smoke"


def test_smoke_run_writes_outputs_and_model_predicts(smoke):
    assert (smoke / "config.json").is_file()
    assert (smoke / "model.zip").is_file()
    assert (smoke / "best_model.zip").is_file()
    assert (smoke / "train.log").is_file()
    assert any((smoke / "tb").rglob("events.out.tfevents.*"))
    model = PPO.load(smoke / "model", device="cpu")
    env = gym.make("Synthax-v0")
    obs, _ = env.reset(seed=0)
    action, _ = model.predict(obs, deterministic=True)
    assert env.action_space.contains(action)
    env.close()


def test_config_has_seeds_and_versions(smoke):
    config = json.loads((smoke / "config.json").read_text())
    assert config["train"]["seed"] == 0
    assert config["train"]["n_envs"] == 2
    assert config["train"]["net_arch"] == [64, 64]
    assert config["seeds"]["validation_levels"] == [20000, 20001]
    assert config["seeds"]["torch_and_numpy"] == 0
    assert config["env"]["randomization"] is None
    for pkg in ("python", "torch", "stable-baselines3", "pybullet", "gymnasium", "numpy"):
        assert config["versions"][pkg]
    assert config["machine"] and config["start_time"] and config["commit"]


def test_randomization_on_runs(tmp_path):
    result = train(tmp_path, "rand", "--total-timesteps", "1024", "--randomization", "on")
    assert result.returncode == 0, result.stderr[-2000:]
    config = json.loads((tmp_path / "rand" / "config.json").read_text())
    assert config["env"]["randomization"]["scale_k"] == 1.0


def test_vec_normalize_saves_statistics_and_evaluation_loads_them(tmp_path):
    result = train(tmp_path, "norm", "--total-timesteps", "1024", "--vec-normalize")
    assert result.returncode == 0, result.stderr[-2000:]
    run = tmp_path / "norm"
    assert json.loads((run / "config.json").read_text())["train"]["vec_normalize"] is True
    assert (run / "vecnormalize.pkl").is_file()
    assert (run / "best_vecnormalize.pkl").is_file()
    out = tmp_path / "report.md"
    result = evaluate(run / "model", "--vecnormalize", str(run / "vecnormalize.pkl"),
                      "--out", str(out), "--json", "--target", "0.0")
    assert result.returncode == 0, result.stderr[-2000:]
    data = json.loads(out.with_suffix(".json").read_text())
    assert data["success"] + data["collision"] + data["timeout"] == 3
    assert data["vecnormalize"].endswith("vecnormalize.pkl")


def test_tuning_options_are_saved_and_applied(tmp_path):
    result = train(tmp_path, "tuned", "--total-timesteps", "1024", "--lr-schedule", "linear",
                   "--learning-rate", "1e-4", "--net-arch", "32,16", "--ent-coef", "0.005")
    assert result.returncode == 0, result.stderr[-2000:]
    run = tmp_path / "tuned"
    cfg = json.loads((run / "config.json").read_text())["train"]
    assert cfg["lr_schedule"] == "linear"
    assert cfg["learning_rate"] == 1e-4
    assert cfg["net_arch"] == [32, 16]
    assert cfg["ent_coef"] == 0.005
    model = PPO.load(run / "model", device="cpu")
    assert model.lr_schedule(1.0) == pytest.approx(cfg["learning_rate"])
    assert model.lr_schedule(0.0) == 0.0
    assert model.policy.net_arch == [32, 16]
    assert model.ent_coef == 0.005
    result = evaluate(run / "model", "--target", "0.0")
    assert result.returncode == 0, result.stderr[-2000:]


def test_existing_run_is_not_overwritten(smoke):
    result = train(smoke.parent, "smoke", "--total-timesteps", "1024")
    assert result.returncode != 0
    assert "already exists" in result.stderr + result.stdout


def test_evaluation_counts_add_up(smoke, tmp_path):
    out = tmp_path / "report.md"
    result = evaluate(smoke / "model", "--out", str(out), "--json", "--target", "0.0")
    assert result.returncode == 0, result.stderr[-2000:]
    data = json.loads(out.with_suffix(".json").read_text())
    assert data["episodes"] == 3
    assert data["success"] + data["collision"] + data["timeout"] == 3
    assert data["seeds"] == [10000, 10002]
    assert out.read_text(encoding="utf-8").startswith("# Policy evaluation")


def test_evaluation_exits_nonzero_below_target(smoke):
    result = evaluate(smoke / "model", "--target", "1.1")
    assert result.returncode == 1
    assert "FAIL" in result.stdout


def test_wilson_interval():
    low, high = wilson(50, 100)
    assert (low, high) == pytest.approx((0.4038, 0.5962), abs=1e-3)
    assert wilson(0, 10)[0] == 0.0
    assert wilson(10, 10)[1] == 1.0
