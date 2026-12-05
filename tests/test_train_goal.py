"""scripts/train_goal.py: tiny runs, the progress file, STOP, resume and the exported model. Skipped without SB3."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402

from synthax.models.numpy_mlp import load_mlp  # noqa: E402
from synthax.sim.goal_env import CustomSource, GoalEnv  # noqa: E402
from test_goal_env import NARROW_GAP  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "train_goal.py"
PROGRESS_KEYS = {"step", "wall_seconds", "stage", "stage_success", "episodes", "success", "collision", "timeout",
                 "mean_return"}


def train(cwd, *args):
    result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    return result.stdout


def progress(run):
    return [json.loads(line) for line in (run / "progress.jsonl").read_text().splitlines()]


def test_map_run_progress_stop_resume_and_export(tmp_path):
    doc = tmp_path / "narrow_gap.json"
    doc.write_text(json.dumps(NARROW_GAP))
    run = tmp_path / "run"
    train(tmp_path, "--map", str(doc), "--out", str(run), "--total-timesteps", "300", "--n-envs", "1",
          "--checkpoint-freq", "256", "--seed", "3")

    for name in ("config.json", "train.log", "curriculum.json", "model.zip", "vecnormalize.pkl", "best_model.zip",
                 "best_vecnormalize.pkl", "best.json", "checkpoints/model_512_steps.zip",
                 "checkpoints/model_vecnormalize_512_steps.pkl", "checkpoints/curriculum_512_steps.json"):
        assert (run / name).is_file(), name
    config = json.loads((run / "config.json").read_text())
    source = CustomSource(NARROW_GAP)
    assert config["env_id"] == "Synthax-Goal-v0" and config["goal"]["map_hash"] == source.map_hash
    assert config["train"]["lr_schedule"] == "linear" and config["train"]["vec_normalize"] is True
    lines = progress(run)
    assert lines and all(set(line) == PROGRESS_KEYS for line in lines)
    assert lines[-1]["step"] == 512 and lines[-1]["stage"] == "a"
    for line in lines:
        rates = [line[k] for k in ("success", "collision", "timeout")]
        assert all(r is None for r in rates) or sum(rates) == pytest.approx(1.0)

    # Export: the .npz acts like the PPO policy and its record names the map, seed and steps.
    record = json.loads((tmp_path / "models" / "goal_run.json").read_text())
    assert record["env_id"] == "Synthax-Goal-v0" and record["obs_dim"] == 24 and record["seed"] == 3
    assert record["map_hash"] == source.map_hash and record["steps"] == json.loads((run / "best.json").read_text())["step"]
    mlp = load_mlp(tmp_path / "models" / "goal_run.npz")
    assert mlp.manifest["env_id"] == "Synthax-Goal-v0" and mlp.manifest["obs_dim"] == 24
    env = GoalEnv(source)
    obs, _ = env.reset(seed=0)
    expected, _ = PPO.load(run / "best_model", device="cpu").predict(obs, deterministic=True)
    np.testing.assert_allclose(mlp.act(obs), np.clip(expected, -1, 1), atol=1e-5)

    # A STOP file ends a resumed run cleanly at its first look, and is removed.
    (run / "STOP").write_text("")
    out = train(tmp_path, "--out", str(run), "--resume", "--total-timesteps", "100000", "--n-envs", "1")
    assert "STOP file found" in out and not (run / "STOP").exists()
    stopped = progress(run)[-1]["step"]
    assert 512 < stopped < 1024 and (run / f"checkpoints/model_{stopped}_steps.zip").is_file()

    # Resume continues from the newest checkpoint with the saved curriculum.
    train(tmp_path, "--out", str(run), "--resume", "--total-timesteps", "1024")
    lines = progress(run)
    assert lines[-1]["step"] >= 1024 and [line["step"] for line in lines] == sorted(line["step"] for line in lines)
    assert lines[-1]["wall_seconds"] >= lines[0]["wall_seconds"]
    assert len(json.loads((run / "config.json").read_text())["resumes"]) == 2


def test_junction_run_exports_the_tracks_layout(tmp_path):
    run = tmp_path / "junction"
    train(tmp_path, "--junction", "--out", str(run), "--total-timesteps", "200", "--n-envs", "1")
    record = json.loads((tmp_path / "models" / "goal_junction.json").read_text())
    assert record["obs_dim"] == 36 and record["map_hash"] is None and record["map"] == "junction"
    assert progress(run)[-1]["stage"] == "a"


def test_refuses_an_existing_run_folder(tmp_path):
    result = subprocess.run([sys.executable, str(SCRIPT), "--junction", "--out", str(tmp_path)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode != 0 and "already exists" in result.stderr
