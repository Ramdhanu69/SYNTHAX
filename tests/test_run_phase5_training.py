"""scripts/run_phase5_training.py: run list, restart logic and the train.py command (no training)."""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from run_phase5_training import RUNS, command, plan  # noqa: E402


def test_nine_runs_a_then_b():
    assert [r[0] for r in RUNS] == [f"model_a_s{s}" for s in range(1, 5)] + [f"model_b_s{s}" for s in range(5)]
    assert all(rand == "off" for name, _, rand in RUNS if name.startswith("model_a"))
    assert all(rand == "on" for name, _, rand in RUNS if name.startswith("model_b"))


def test_plan_skips_done_resumes_interrupted_and_flags_stale(tmp_path):
    (tmp_path / "model_a_s1").mkdir()
    (tmp_path / "model_a_s1" / "model.zip").touch()
    (tmp_path / "model_a_s2" / "checkpoints").mkdir(parents=True)
    (tmp_path / "model_a_s2" / "checkpoints" / "model_250000_steps.zip").touch()
    (tmp_path / "model_a_s3").mkdir()
    actions = {name: action for name, *_, action in plan(tmp_path)}
    assert actions["model_a_s1"] == "skip"
    assert actions["model_a_s2"] == "resume"
    assert actions["model_a_s3"] == "stale"
    assert actions["model_b_s0"] == "train"


def test_command_matches_model_a_v4_configuration(tmp_path):
    cmd = command("model_b_s3", 3, "on", False, tmp_path)
    joined = " ".join(cmd[2:])
    for part in ("--total-timesteps 5000000", "--seed 3", "--n-envs 8", "--vec-normalize", "--lr-schedule linear",
                 "--eval-episodes 100", "--eval-freq 250000", "--randomization on"):
        assert part in joined
    assert "--resume" not in cmd and command("x", 1, "off", True, tmp_path)[-1] == "--resume"
