"""scripts/train_check.py: a fake training run through the app's API, its milestones driven in a session."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_train_check_passes():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "train_check.py")], cwd=ROOT, capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "milestones untrained, stage_b, final" in run.stdout and "100 steps" in run.stdout
    assert run.stdout.strip().endswith("ok")
