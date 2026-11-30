import csv
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "trace_summary.py"


def test_trace_summary_cli_on_synthetic_trace(tmp_path: Path):
    trace_path = tmp_path / "trace.json"
    csv_path = tmp_path / "trace.csv"
    trace = {
        "scene": "cli_test",
        "dt": 0.2,
        "frames": [
            {"step": 0, "poses": {"ego": [0.0, 0.0, 0.0], "bot": [2.0, 0.0, 0.0]}, "events": []},
            {"step": 1, "poses": {"ego": [1.0, 0.0, 0.0], "bot": [1.5, 0.0, 0.0]}, "events": [{"type": "goal"}]},
        ],
    }
    trace_path.write_text(json.dumps(trace), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(trace_path), "--csv", str(csv_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "scene: cli_test" in proc.stdout
    assert "duration: 0.200 s" in proc.stdout
    assert "min_clearance: 0.500 m" in proc.stdout
    assert "goal_reached: True" in proc.stdout

    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 4
