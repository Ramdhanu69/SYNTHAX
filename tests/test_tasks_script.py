"""``tasks.ps1``: the task names, the scripts they call and the message for an unknown one."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "tasks.ps1").read_text(encoding="utf-8")
BLOCK = re.search(r"\$tasks = \[ordered\]@\{(.*?)\n\}", TEXT, flags=re.S).group(1)
NAMES = re.findall(r"(?m)^\s*(\w+)\s*=\s*@\(", BLOCK)


def test_the_named_tasks_are_there_and_their_scripts_exist():
    assert NAMES == ["app", "test", "check", "doctor", "backup", "shortcut"]
    scripts = re.findall(r'"(scripts/[^"]+)"', BLOCK)
    assert len(scripts) == 4
    for script in scripts:
        assert (ROOT / script).is_file(), script


@pytest.mark.skipif(shutil.which("powershell") is None, reason="needs Windows PowerShell")
def test_an_unknown_task_is_named_with_the_known_ones():
    command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tasks.ps1"), "fly"]
    done = subprocess.run(command, capture_output=True, text=True, timeout=50)
    assert done.returncode == 1
    assert "Unknown task 'fly'" in done.stdout and ", ".join(NAMES) in done.stdout
