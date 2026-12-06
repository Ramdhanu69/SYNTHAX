"""scripts/drone_check.py: the end-to-end drone check passes."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "drone_check.py"


def test_drone_check_passes():
    run = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=55)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "drone check passed" in run.stdout
    assert run.stdout.count("ok: ") == 2
