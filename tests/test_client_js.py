"""The demo view's JavaScript modules, tested with ``node --test`` (skipped without Node)."""

import shutil
import subprocess
from pathlib import Path

import pytest

JS_TESTS = Path(__file__).resolve().parent / "js"
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("test_file", sorted(p.name for p in JS_TESTS.glob("*.test.mjs")))
def test_js_module(test_file):
    run = subprocess.run([NODE, "--test", str(JS_TESTS / test_file)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
