"""``scripts/plot_progress.py``: the SVG parses, one line per series, one marker per stage change."""

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import plot_progress  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"


def write_run(folder: Path, stages: list[str]) -> None:
    folder.mkdir()
    lines = [
        json.dumps({"step": 100 * (i + 1), "stage": s, "success": 0.5, "collision": 0.1, "timeout": 0.4})
        for i, s in enumerate(stages)
    ]
    (folder / "progress.jsonl").write_text("\n".join(lines) + '\n{"step": 9')  # half-written last line


def test_the_curve_has_three_series_and_the_stage_markers(tmp_path):
    write_run(tmp_path / "run <1>" if sys.platform != "win32" else tmp_path / "run & 1", ["a", "a", "b", "b", "c1"])
    [run] = tmp_path.iterdir()
    assert plot_progress.main([str(run), "--out", str(tmp_path / "c.svg")]) == 0
    text = (tmp_path / "c.svg").read_text(encoding="utf-8")
    root = ET.fromstring(text)
    lines = root.findall(f"{SVG}polyline")
    assert [p.get("class") for p in lines] == ["success", "collision", "timeout"]
    assert all(len(p.get("points").split()) == 5 for p in lines)
    assert len([e for e in root.iter(f"{SVG}line") if e.get("class") == "stage"]) == 2
    assert text.count("http") == 1 and "href" not in text and "url(" not in text  # only the SVG namespace


def test_a_single_stage_has_no_marker_and_the_default_output_sits_beside_the_run(tmp_path):
    write_run(tmp_path / "run", ["a", "a"])
    assert plot_progress.main([str(tmp_path / "run" / "progress.jsonl")]) == 0
    assert 'class="stage"' not in (tmp_path / "run" / "progress.svg").read_text(encoding="utf-8")


def test_a_missing_or_empty_run_fails(tmp_path):
    assert plot_progress.main([str(tmp_path / "nothing.jsonl")]) == 1
    (tmp_path / "progress.jsonl").write_text("")
    assert plot_progress.main([str(tmp_path)]) == 1
    assert not (tmp_path / "progress.svg").exists()
