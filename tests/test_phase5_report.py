"""scripts/phase5_report.py on ten synthetic worlds.json files (torch-free)."""

import json
import sys
from pathlib import Path

from synthax.eval import settings

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from phase5_report import GROUPS, main  # noqa: E402


def write_worlds(path: Path, hrp_rate: float, n: int = 10) -> None:
    episodes = []
    for setting, levels in settings(range(30000, 30000 + n), range(30000, 30000 + n // 2)):
        rate = hrp_rate if setting == "HRP" else 0.8
        for i, seed in enumerate(levels):
            outcome = "success" if i < round(rate * len(levels)) else "timeout"
            episodes.append({"world": setting, "level_seed": seed, "param_seed": seed, "outcome": outcome,
                             "steps": 50, "return": 0.0})
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({
        "name": path.parent.name, "model": "m.zip", "vecnormalize": None, "levels": [30000, 30000 + n - 1],
        "curve_levels": [30000, 30000 + n // 2 - 1], "hrp_effects": {"wind_fraction": 0.25}, "seconds": 1.0,
        "machine": "test", "versions": {"python": "3"}, "episodes": episodes,
    }))


def test_report_written_and_conclusion_kept(tmp_path, capsys):
    for g, names in GROUPS.items():
        for i, name in enumerate(names):
            write_worlds(tmp_path / "runs" / name / "worlds.json",(0.3 if g == "A" else 0.6) + 0.1 * (i % 2))
    md, js = tmp_path / "report.md", tmp_path / "report.json"
    args = ["--runs-dir", str(tmp_path / "runs"), "--md", str(md), "--json", str(js)]
    assert main(args) == 0
    assert "REPORT CARD" in capsys.readouterr().out
    report = json.loads(js.read_text())
    assert report["seeds"] == {"A": 5, "B": 5}
    assert report["tests"]["HRP"]["significant"] and report["inputs"]["model_b_s4"]["model"] == "m.zip"
    assert "Honesty note" in md.read_text()

    md.write_text(md.read_text() + "\n## Conclusion\n\nHand-written text.\n")
    assert main(args) == 0
    assert md.read_text().endswith("## Conclusion\n\nHand-written text.\n")
    assert md.read_text().count("## Conclusion") == 1


def test_missing_input_fails(tmp_path):
    assert main(["--runs-dir", str(tmp_path), "--md", str(tmp_path / "r.md"), "--json", str(tmp_path / "r.json")]) == 1
