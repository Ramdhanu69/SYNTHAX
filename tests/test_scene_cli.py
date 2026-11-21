"""The ``python -m synthax.scene`` command line."""

import subprocess
import sys

from synthax.scene import load_scene, scene_hash
from synthax.scene.__main__ import main


def test_from_level_validate_hash(tmp_path, capsys):
    out = tmp_path / "l.json"
    assert main(["from-level", "--seed", "7", "--out", str(out)]) == 0
    assert main(["validate", str(out)]) == 0
    assert "ok: level_seed_7" in capsys.readouterr().out
    assert main(["hash", str(out)]) == 0
    assert capsys.readouterr().out.strip() == scene_hash(load_scene(out))


def test_validate_reports_the_path_and_exits_1(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text('{"format": "nope", "version": 1, "bounds": {}, "ego": {}}')
    assert main(["validate", str(bad)]) == 1
    assert "format: expected" in capsys.readouterr().err
    assert main(["validate", str(tmp_path / "missing.json")]) == 1


def test_module_runs_as_a_script(tmp_path):
    out = tmp_path / "l.json"
    run = subprocess.run(
        [sys.executable, "-m", "synthax.scene", "from-level", "--seed", "3", "--out", str(out)],
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr
    assert load_scene(out).name == "level_seed_3"
