"""``scripts/make_shortcut.py``: the dry run and the non-Windows path (neither creates anything)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import make_shortcut  # noqa: E402


def test_dry_run_prints_the_shortcut_and_creates_nothing(tmp_path, capsys):
    assert make_shortcut.main(["--dry-run", "--name", "Car lab", "--desktop", str(tmp_path)], platform="win32") == 0
    out = capsys.readouterr().out
    assert str(tmp_path.resolve() / "Car lab.lnk") in out
    assert "pythonw.exe" in out
    assert "-m synthax.app --port 8765" in out
    assert str(make_shortcut.REPO) in out
    assert list(tmp_path.iterdir()) == []


def test_other_systems_get_a_message_and_exit_0(tmp_path, capsys):
    assert make_shortcut.main(["--desktop", str(tmp_path)], platform="linux") == 0
    assert "only made on Windows" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("argv", [["--name", "..\\evil"], ["--name", " "], ["--desktop", "no-such-folder-here"]])
def test_bad_names_and_folders_are_refused(argv):
    with pytest.raises(SystemExit) as stopped:
        make_shortcut.main(["--dry-run", *argv], platform="win32")
    assert stopped.value.code == 2
