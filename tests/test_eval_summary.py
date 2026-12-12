"""``scripts/eval_summary.py`` with synthetic evaluation files."""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import eval_summary  # noqa: E402


def result(success: float, collision: float, steps: float) -> dict:
    return {
        "episodes": 20, "success": {"rate": success, "wilson95": [success / 2, min(1.0, success + 0.1)]},
        "collision": {"rate": collision}, "timeout": {"rate": 1 - success - collision}, "mean_steps": steps,
    }


def write(path: Path, map_name: str, model: str) -> None:
    path.write_text(json.dumps({
        "map": map_name, "map_hash": None, "model": model, "expert": "path follower",
        "results": {"model": result(0.75, 0.05, 210.4), "expert": result(0.5, 0.0, 600.0)},
    }))


def test_two_maps_merge_into_one_table_and_csv(tmp_path, capsys):
    write(tmp_path / "b.json", "custom_maps\\gap-12ab.json", "models\\m1.npz")
    write(tmp_path / "a.json", "junction", "models/m2.npz")
    (tmp_path / "other.json").write_text("{}")

    assert eval_summary.main(["--dir", str(tmp_path), "--out", str(tmp_path / "out")]) == 0
    assert "skipped other.json" in capsys.readouterr().err
    table = (tmp_path / "out" / "summary.md").read_text(encoding="utf-8").splitlines()
    assert len(table) == 2 + 4
    assert table[2] == "| gap-12ab | m1 | m1 | 20 | 75.0% (37.5% to 85.0%) | 5.0% | 20.0% | 210 |"
    assert table[4].startswith("| junction | m2 | m2 |") and "| path follower | m2 |" in table[5]
    with (tmp_path / "out" / "summary.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["map"] for r in rows] == ["gap-12ab", "gap-12ab", "junction", "junction"]
    assert float(rows[0]["success_low"]) == 0.375 and float(rows[1]["mean_steps"]) == 600.0


def test_no_evaluations_fails(tmp_path):
    assert eval_summary.main(["--dir", str(tmp_path)]) == 1
    assert list(tmp_path.iterdir()) == []
