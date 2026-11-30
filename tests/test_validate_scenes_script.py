import subprocess
import sys
from pathlib import Path

from synthax.scene import dump_scene, load_scene

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "validate_scenes.py"


def test_validate_scenes_passes_on_repo_scenes():
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "corridor.json" in proc.stdout
    assert "OK" in proc.stdout


def test_validate_scenes_exits_nonzero_on_failure(tmp_path: Path):
    good = load_scene(Path("scenes/corridor.json"))
    dump_scene(good, tmp_path / "good.json")
    (tmp_path / "bad.json").write_text('{"format": "synthax-scene"}', encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--dir", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "good.json" in proc.stdout
    assert "bad.json" in proc.stdout
    assert "FAIL" in proc.stdout
