"""The client's detectObjects (static/js/objects.js) agrees with frames.detect_objects."""

import json
import math
import shutil
import subprocess

import pytest

from synthax.server.frames import detect_objects
from synthax.server.http_server import STATIC_DIR

NODE = shutil.which("node")
CASES = [
    ((0.0, 0.0, 0.0, 1.0, 0.0), [("a", "car", 3.0, 0.0, -1.0, 0.0), ("b", "car", 1.0, 2.0, 0.0, -0.5)]),
    ((0.0, -2.0, math.pi / 2, 0.0, 1.0), [("c", "car", 2.0, 0.7, -1.0, 0.0), ("far", "car", 9.0, 0.0, 0.0, 0.0)]),
    ((1.2, -0.4, -2.5, 0.3, -0.7), [("p", "pedestrian", 0.2, -1.0, 0.1, 0.4), ("o", "obstacle", 1.5, 0.0, 0.0, 0.0)]),
]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_js_and_python_detection_agree():
    module = (STATIC_DIR / "js" / "objects.js").as_uri()
    script = (
        f"import {{ detectObjects }} from {json.dumps(module)};"
        f"const cases = {json.dumps(CASES)};"
        "console.log(JSON.stringify(cases.map(([ego, others]) => detectObjects(ego, others))));"
    )
    run = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    js = json.loads(run.stdout)
    for (ego, others), got in zip(CASES, js):
        want = detect_objects(ego, others)
        assert [o["id"] for o in got] == [o["id"] for o in want]
        for g, w in zip(got, want):
            assert g["risk"] == w["risk"] and g["kind"] == w["kind"]
            for key in ("distance", "tca", "dca"):
                assert g[key] == pytest.approx(w[key], abs=2e-4)
            assert g["position"] == pytest.approx(w["position"], abs=2e-4)
            assert g["velocity"] == pytest.approx(w["velocity"], abs=2e-4)
