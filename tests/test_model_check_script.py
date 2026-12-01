"""scripts/model_check.py: the end-to-end bring-your-own-model check passes."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "model_check.py"


def test_model_check_passes():
    run = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=55)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "model check passed" in run.stdout
    assert run.stdout.count("ok: ") == 3
