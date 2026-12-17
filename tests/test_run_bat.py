"""run.bat: the one-click launcher finds Python, starts the app and the page is served (Windows only)."""

import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="run.bat is a Windows launcher")


def test_run_bat_starts_the_app_from_any_folder(tmp_path):
    env = dict(os.environ, SYNTHAX_PYTHON=sys.executable)
    app = subprocess.Popen(["cmd", "/c", str(ROOT / "run.bat"), "--no-window", "--port", "0"], cwd=tmp_path, env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        url, seen = None, []
        for line in app.stdout:  # the app prints its address once it listens
            seen.append(line)
            m = re.search(r"serving on (http://127\.0\.0\.1:\d+)/", line)
            if m:
                url = m.group(1)
                break
        assert url, "the launcher did not start the app:\n" + "".join(seen)
        with urllib.request.urlopen(url + "/", timeout=10) as resp:
            assert resp.status == 200
            assert 'id="screen-home"' in resp.read().decode("utf-8")
    finally:
        # cmd starts python as a child, so end the whole tree; this is the process the test started
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(app.pid)], capture_output=True)
        app.wait(30)
