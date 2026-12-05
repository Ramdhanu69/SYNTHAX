"""scripts/app_check.py: the desktop app serves its page and every asset of every route."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_app_check_passes():
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "app_check.py")], cwd=ROOT, capture_output=True, text=True,
                         timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    assert "4 routes" in run.stdout and run.stdout.strip().endswith("ok")
    assets = int(run.stdout.split(" routes and ")[1].split()[0])
    assert assets >= 25, "the style sheet, app.js and the module graph"
