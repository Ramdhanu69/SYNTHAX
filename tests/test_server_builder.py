"""The client's scene builder: what it exports validates and runs on the server."""

import json
import math
import re

import pytest
from server_helpers import Live

from synthax.scene import scene_from_dict
from synthax.server.http_server import STATIC_DIR


def template():
    """The builder's starting scene, read from app.js (written there as strict JSON)."""
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    m = re.search(r"/\* scene-template \*/\s*const SCENE_TEMPLATE = (\{.*?\});\s*/\* end scene-template \*/", script, re.S)
    assert m, "the scene template markers are missing from app.js"
    return json.loads(m.group(1))


def r3(x):
    return round(x * 1000) / 1000


def built_sample():
    """What the builder exports after: New (12 x 8 m), two dragged boxes, start and goal placed."""
    scene = template()
    scene["bounds"]["min"], scene["bounds"]["max"] = [-6.0, -4.0], [6.0, 4.0]
    for i, (a, b) in enumerate((((-1.0, -4.0), (0.0, 2.0)), ((2.0, -1.0), (3.2, 4.0))), start=1):
        scene["obstacles"].append(
            {
                "id": f"b{i}",
                "shape": "box",
                "center": [r3((a[0] + b[0]) / 2), r3((a[1] + b[1]) / 2)],
                "half_extents": [r3(abs(b[0] - a[0]) / 2), r3(abs(b[1] - a[1]) / 2)],
                "yaw": 0,
                "height": 0.5,
                "tag": "builder",
            }
        )
    scene["ego"]["pose"] = [-5.0, -3.0, 0]
    scene["ego"]["goal"]["position"] = [5.0, 3.0]
    scene["ego"]["pose"][2] = r3(math.atan2(6.0, 10.0))
    return scene


def test_template_and_sample_validate():
    scene_from_dict(template())
    scene = scene_from_dict(built_sample())
    assert [o.id for o in scene.obstacles] == ["b1", "b2"]


@pytest.fixture
def live():
    server = Live()
    yield server
    server.close()


def test_exported_json_posts_and_runs(live):
    text = json.dumps(built_sample(), indent=2)  # Export writes JSON.stringify(scene, null, 2)
    status, up = live.call("POST", "/api/scenes", {"scene": json.loads(text)})
    assert status == 201, up
    assert up["summary"]["name"] == "built" and up["summary"]["obstacles"] == 2
    status, view = live.call("POST", "/api/sessions", {"scene": up["id"], "driver": "oracle"})
    assert status == 201
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 30})
    assert status == 200 and body["frame"]["step"] == 30 and not body["frame"]["hud"]["collided_with"]


def test_a_start_placed_inside_a_box_is_refused(live):
    scene = built_sample()
    scene["ego"]["pose"] = [-0.5, 0.0, 0.0]  # inside b1
    status, err = live.call("POST", "/api/scenes", {"scene": scene})
    assert status == 400 and "inside obstacle 'b1'" in err["error"]
