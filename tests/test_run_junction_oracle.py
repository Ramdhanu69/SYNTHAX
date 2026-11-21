"""scripts/run_junction_oracle.py on a few seeds: episodes, tables and the Markdown report."""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from run_junction_oracle import main, run_task  # noqa: E402


def test_run_task_records_every_episode():
    rows = run_task((1, [40000, 40001]))
    assert [r["seed"] for r in rows] == [40000, 40001]
    assert all(r["level"] == 1 and r["outcome"] in ("success", "collision", "timeout") for r in rows)
    assert all(0.0 <= r["min_clearance"] <= 6.0 for r in rows)


def test_main_writes_the_report(tmp_path):
    out = tmp_path / "oracle.md"
    main(["--first", "40000", "--count", "2", "--levels", "0,1", "--workers", "1", "--out", str(out)])
    text = out.read_text(encoding="utf-8")
    for heading in ("# Junction oracle results", "## By traffic level", "## By intent", "## Failures"):
        assert heading in text
    assert "| level 0 | 2 |" in text and "| level 1 | 2 |" in text and "| all | 4 |" in text
    assert "Wilson" in text and "pybullet" in text
