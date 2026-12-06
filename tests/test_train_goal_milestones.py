"""scripts/train_goal.py: latest.npz and the milestone models of a tiny run. Skipped without SB3."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("stable_baselines3")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from synthax.models.numpy_mlp import load_mlp  # noqa: E402
from test_goal_env import NARROW_GAP  # noqa: E402
from train_goal import add_milestone  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "train_goal.py"
KEYS = {"index", "label", "file", "step", "stage", "stage_success"}


def test_latest_and_milestones(tmp_path):
    doc = tmp_path / "narrow_gap.json"
    doc.write_text(json.dumps(NARROW_GAP))
    run = tmp_path / "run"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--map", str(doc), "--out", str(run), "--total-timesteps", "300",
         "--n-envs", "1", "--checkpoint-freq", "256"],
        cwd=tmp_path, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]

    latest = load_mlp(run / "latest.npz")
    assert latest.manifest["env_id"] == "Synthax-Goal-v0" and latest.manifest["obs_dim"] == 24
    entries = json.loads((run / "milestones.json").read_text())
    assert [e["label"] for e in entries] == ["untrained", "final"]
    assert all(set(e) == KEYS for e in entries)
    assert entries[0] == {"index": 0, "label": "untrained", "file": "00_untrained.npz", "step": 0, "stage": "a",
                          "stage_success": None}
    assert entries[1]["file"] == "01_final.npz" and entries[1]["step"] == 512 and entries[1]["stage"] == "a"
    for e in entries:
        assert load_mlp(run / "milestones" / e["file"]).manifest["env_id"] == "Synthax-Goal-v0"
    assert not list(run.glob(".*")) and not list((run / "milestones").glob(".*")), "temporary files are left"
    record = json.loads((tmp_path / "models" / "run.json").read_text())
    assert record["map_name"] == NARROW_GAP["name"]

    # A promotion adds stage_<name>; a later final replaces the earlier one.
    zip_ = run / "checkpoints" / "model_512_steps.zip"
    promoted = add_milestone(run, zip_, "stage_b", 700, "a", 0.72)
    assert promoted["file"] == "02_stage_b.npz" and (run / "milestones" / "02_stage_b.npz").is_file()
    add_milestone(run, zip_, "final", 900, "b", 0.1)
    entries = json.loads((run / "milestones.json").read_text())
    assert [(e["label"], e["file"]) for e in entries] == [
        ("untrained", "00_untrained.npz"), ("stage_b", "02_stage_b.npz"), ("final", "03_final.npz")]
    assert sorted(p.name for p in (run / "milestones").iterdir()) == ["00_untrained.npz", "02_stage_b.npz", "03_final.npz"]
