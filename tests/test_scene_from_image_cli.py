"""``python -m synthax.scene from-image``."""

import subprocess
import sys

import numpy as np

from synthax.scene import load_scene
from synthax.scene.__main__ import main
from synthax.scene.imaging.png import write_png


def _plan(tmp_path, invert=False):
    img = np.full((80, 160, 3), 245, dtype=np.uint8)
    img[10:40, 60:80] = 20
    img[50:70, 100:140] = 20
    if invert:
        img = 255 - img
    path = tmp_path / ("inv.png" if invert else "plan.png")
    write_png(img, path)
    return path


def test_from_image_writes_a_valid_scene(tmp_path, capsys):
    out = tmp_path / "s.json"
    assert main(["from-image", str(_plan(tmp_path)), "--width-m", "8", "--out", str(out)]) == 0
    assert "2 obstacles" in capsys.readouterr().out
    scene = load_scene(out)
    assert scene.name == "plan"
    assert scene.bounds.max[0] - scene.bounds.min[0] == 8.0
    assert main(["validate", str(out)]) == 0


def test_invert_and_name(tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    assert main(["from-image", str(_plan(tmp_path)), "--width-m", "8", "--out", str(a)]) == 0
    assert main(["from-image", str(_plan(tmp_path, True)), "--width-m", "8", "--out", str(b), "--invert", "--name", "plan"]) == 0
    assert a.read_bytes() == b.read_bytes()


def test_errors_exit_1(tmp_path, capsys):
    out = tmp_path / "s.json"
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"nope")
    assert main(["from-image", str(bad), "--width-m", "8", "--out", str(out)]) == 1
    assert "signature" in capsys.readouterr().err
    assert main(["from-image", str(tmp_path / "missing.png"), "--width-m", "8", "--out", str(out)]) == 1
    assert main(["from-image", str(_plan(tmp_path)), "--width-m", "-1", "--out", str(out)]) == 1
    assert "width_m" in capsys.readouterr().err
    assert not out.exists()


def test_module_runs_as_a_script(tmp_path):
    out = tmp_path / "s.json"
    run = subprocess.run(
        [sys.executable, "-m", "synthax.scene", "from-image", str(_plan(tmp_path)), "--width-m", "8", "--out", str(out), "--min-gap", "0.3"],
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr
    assert len(load_scene(out).obstacles) == 2
