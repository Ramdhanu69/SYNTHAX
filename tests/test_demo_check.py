"""scripts/demo_check.py: a junction session through the live server's API."""

import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from demo_check import check_frame  # noqa: E402

FRAME = {
    "step": 3, "driver_status": "approaching", "ego": {"pose": [0, 0, 0], "speed": 0.5, "yaw_rate": 0.0},
    "hud": {"speed": 0.5, "goal_distance": 4.0, "time": 0.1, "collided_with": None, "success": False, "intent": "left"},
    "objects": [{"id": "bot1", "kind": "car", "position": [1, 0], "velocity": [0, 0], "distance": 1.0, "tca": 0.0, "dca": 1.0, "risk": 0}],
}


def test_the_script_passes_against_a_live_server():
    run = subprocess.run([sys.executable, str(SCRIPTS / "demo_check.py")], capture_output=True, text=True, timeout=55)
    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout.startswith("ok ")
    assert '"trace_frames": 151' in run.stdout


def test_frame_checks_name_what_is_missing():
    assert check_frame(FRAME) == []
    assert check_frame({**FRAME, "objects": None}) == ["step 3: no objects list"]
    broken = {**FRAME, "hud": {"speed": 0.5}, "driver_status": "", "objects": [{**FRAME["objects"][0], "risk": 5}]}
    problems = check_frame(broken)
    assert len(problems) == 3
    assert any("HUD lacks" in p and "intent" in p for p in problems)
    assert any("driver status" in p for p in problems) and any("bot1" in p for p in problems)
