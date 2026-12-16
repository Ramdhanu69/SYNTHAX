"""scripts/train_drone.py: tiny runs, the files, STOP, --max-hours, resume, --init-from and the export. Skipped without SB3."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

from stable_baselines3 import PPO  # noqa: E402

from synthax.drone.env import OBS_SIZE  # noqa: E402
from synthax.models.numpy_mlp import load_mlp  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "train_drone.py"
PROGRESS_KEYS = {"step", "wall_seconds", "stage", "stage_success", "episodes", "success", "collision", "timeout",
                 "mean_return"}


def train(cwd, *args):
    result = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    return result.stdout


def progress(run):
    return [json.loads(line) for line in (run / "progress.jsonl").read_text().splitlines()]


def test_run_files_export_stop_and_resume(tmp_path):
    run = tmp_path / "run"
    train(tmp_path, "--out", str(run), "--total-timesteps", "300", "--n-envs", "1", "--checkpoint-freq", "256",
          "--seed", "3")
    for name in ("config.json", "train.log", "curriculum.json", "model.zip", "vecnormalize.pkl", "best_model.zip",
                 "best_vecnormalize.pkl", "best.json", "latest.npz", "milestones.json",
                 "checkpoints/model_512_steps.zip", "checkpoints/model_vecnormalize_512_steps.pkl",
                 "checkpoints/curriculum_512_steps.json"):
        assert (run / name).is_file(), name
    config = json.loads((run / "config.json").read_text())
    assert config["env_id"] == "Synthax-Drone-v0" and config["drone"]["start_stage"] == "a"
    assert config["train"]["lr_schedule"] == "linear" and config["train"]["vec_normalize"] is True
    lines = progress(run)
    assert lines and all(set(line) == PROGRESS_KEYS for line in lines)
    assert lines[-1]["step"] == 512 and lines[-1]["stage"] == "a"
    labels = [m["label"] for m in json.loads((run / "milestones.json").read_text())]
    assert labels == ["untrained", "final"]

    # The export: a weights-only model that acts like the SB3 policy, and its record.
    record = json.loads((tmp_path / "models" / "run.json").read_text())
    assert record["env_id"] == "Synthax-Drone-v0" and record["obs_dim"] == OBS_SIZE and record["seed"] == 3
    assert record["stage"] == "a" and record["steps"] == json.loads((run / "best.json").read_text())["step"]
    mlp = load_mlp(tmp_path / "models" / "run.npz")
    assert mlp.manifest["env_id"] == "Synthax-Drone-v0" and mlp.manifest["obs_dim"] == OBS_SIZE
    policy = PPO.load(run / "best_model", device="cpu")
    for obs in np.random.default_rng(0).uniform(-1, 1, (20, OBS_SIZE)).astype(np.float32):
        expected, _ = policy.predict(obs, deterministic=True)
        np.testing.assert_allclose(mlp.act(obs), np.clip(expected, -1, 1), atol=1e-5)

    # A STOP file ends a resumed run cleanly at its first look, and is removed.
    (run / "STOP").write_text("")
    out = train(tmp_path, "--out", str(run), "--resume", "--total-timesteps", "100000", "--n-envs", "1")
    assert "STOP file found" in out and not (run / "STOP").exists()
    stopped = progress(run)[-1]["step"]
    assert 512 < stopped < 1024 and (run / f"checkpoints/model_{stopped}_steps.zip").is_file()

    # Resume continues from the newest checkpoint; --max-hours ends it early and cleanly.
    out = train(tmp_path, "--out", str(run), "--resume", "--total-timesteps", "1000000", "--max-hours", "0.00001")
    assert "--max-hours reached" in out and progress(run)[-1]["step"] < 1000000
    lines = progress(run)
    assert [line["step"] for line in lines] == sorted(line["step"] for line in lines)
    assert len(json.loads((run / "config.json").read_text())["resumes"]) == 2

    # A new run from another run's weights, at a later stage.
    later = tmp_path / "later"
    train(tmp_path, "--out", str(later), "--total-timesteps", "200", "--n-envs", "1", "--start-stage", "d2",
          "--init-from", str(run / "best_model.zip"))
    assert progress(later)[-1]["stage"] == "d2"
    record = json.loads((tmp_path / "models" / "later.json").read_text())
    assert record["start_stage"] == "d2" and record["init_from"].endswith("best_model.zip")
    untrained = load_mlp(later / "milestones" / "00_untrained.npz")
    obs = np.zeros(OBS_SIZE, dtype=np.float32)
    np.testing.assert_allclose(untrained.act(obs), np.clip(policy.predict(obs, deterministic=True)[0], -1, 1),
                               atol=1e-5)  # the weights came over


def test_latest_npz_is_refreshed_between_checkpoints(tmp_path):
    """A viewer watching the run loads latest.npz at every attempt, so it must not wait for a checkpoint."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import train_drone as t; t.LATEST_EVERY = 128; "
        "real, seen = t.write_npz, []; "
        "t.write_npz = lambda mlp, path: (seen.append((path.name, 'action_std' in mlp.manifest)), real(mlp, path)); "
        "t.main(['--out', sys.argv[2], '--total-timesteps', '300', '--n-envs', '1', '--checkpoint-freq', '100000']); "
        "print('noisy', [int(n) for f, n in seen if f == 'latest.npz']); "
        "print('untrained noisy', ('00_untrained.npz', True) in seen)"
    )
    run = tmp_path / "run"
    result = subprocess.run([sys.executable, "-c", code, str(SCRIPT.parent), str(run)], cwd=tmp_path,
                            capture_output=True, text=True, timeout=180)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    noisy = result.stdout.split("noisy [")[1].split("]")[0].split(", ")
    assert len(noisy) >= 4, result.stdout[-500:]  # at 128, 256, 384 and 512 steps, then the final checkpoint
    assert set(noisy[:-1]) == {"1"} and noisy[-1] == "0", "it carries the exploration noise while training only"
    assert "untrained noisy True" in result.stdout
    assert not (run / ".latest.zip").exists()


def test_refuses_bad_arguments(tmp_path):
    for args in (["--out", str(tmp_path)], ["--out", str(tmp_path / "x"), "--resume", "--start-stage", "b"],
                 ["--out", str(tmp_path / "y"), "--start-stage", "z"], ["--out", str(tmp_path / "w"), "--max-hours", "0"]):
        result = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, timeout=60)
        assert result.returncode != 0, args
