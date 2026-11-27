"""``POST /api/scenes``: uploaded scene JSON and PNG plans, with bad input."""

import base64
import http.client
import json

import numpy as np
import pytest
from server_helpers import Live

from synthax.scene import load_scene
from synthax.scene.imaging.png import write_png
from synthax.server.uploads import MAX_BODIES, UploadError, scene_from_upload


@pytest.fixture
def live():
    server = Live(scenes_dir="scenes")
    yield server
    server.close()


def _png(h=80, w=160):
    img = np.full((h, w, 3), 240, dtype=np.uint8)
    img[10:40, 60:80] = 10
    img[60:70, 10:20] = (0, 210, 0)
    img[10:20, 140:150] = (220, 0, 0)
    return base64.b64encode(write_png(img)).decode()


def test_scene_json_upload_then_a_session(live):
    corridor = json.loads(open("scenes/corridor.json", encoding="utf-8").read())
    status, body = live.call("POST", "/api/scenes", {"scene": corridor})
    assert status == 201 and body["id"].startswith("upload:") and body["summary"]["obstacles"] == 2
    assert body["id"] in [e["id"] for e in live.call("GET", "/api/scenes")[1]["scenes"]]
    status, sess = live.call("POST", "/api/sessions", {"scene": body["id"], "driver": "oracle"})
    assert status == 201 and sess["scene"]["name"] == "corridor"


def test_png_upload(live):
    status, body = live.call("POST", "/api/scenes", {"png_base64": _png(), "width_m": 8, "name": "plan"})
    assert status == 201 and body["summary"]["name"] == "plan" and body["summary"]["obstacles"] == 1
    assert live.call("POST", "/api/sessions", {"scene": body["id"]})[0] == 201


@pytest.mark.parametrize(
    "body, message",
    [
        ({}, "expected a scene or png_base64"),
        ({"scene": {"format": "nope"}}, "scene: version: missing key"),
        ({"scene": []}, "scene: "),
        ({"scene": {}, "png_base64": ""}, "unknown key next to scene"),
        ({"png_base64": "!!!", "width_m": 5}, "not valid base64"),
        ({"png_base64": base64.b64encode(b"GIF89a").decode(), "width_m": 5}, "signature"),
        ({"png_base64": _png()}, "width_m: required"),
        ({"png_base64": _png(), "width_m": 0}, "width_m"),
        ({"png_base64": _png(), "width_m": 5, "invert": "yes"}, "invert"),
        ({"png_base64": _png(), "width_m": 5, "min_gap": "1"}, "min_gap"),
        ({"png_base64": _png(), "width_m": 5, "name": "x" * 101}, "name"),
        ({"png_base64": _png(), "width_m": 5, "dpi": 300}, "dpi: unknown key"),
    ],
)
def test_bad_uploads(live, body, message):
    status, err = live.call("POST", "/api/scenes", body)
    assert status == 400 and message in err["error"], err


def test_scene_with_a_blocked_route_and_oversized_images(live):
    img = np.full((50, 100, 3), 240, dtype=np.uint8)
    img[:, 48:56] = 0
    body = {"png_base64": base64.b64encode(write_png(img)).decode(), "width_m": 10}
    status, err = live.call("POST", "/api/scenes", body)
    assert status == 400 and "no route" in err["error"]
    big = base64.b64encode(write_png(np.zeros((1100, 1000), dtype=np.uint8))).decode()
    status, err = live.call("POST", "/api/scenes", {"png_base64": big, "width_m": 10})
    assert status == 400 and "out of range" in err["error"]


def test_duplicate_keys_and_size_limit(live):
    status, err = live.call("POST", "/api/scenes", raw=b'{"scene": {}, "scene": {}}')
    assert status == 400 and "duplicate key" in err["error"]
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.request("POST", "/api/scenes", body=b"x" * (2 * 1024 * 1024 + 1), headers={"Content-Type": "application/json"})
    assert conn.getresponse().status == 413
    conn.close()


def test_too_many_bodies():
    scene = load_scene("scenes/corridor.json").to_dict()
    scene["obstacles"] = [
        {"id": f"b{i}", "shape": "box", "center": [-4.9 + 0.0049 * i, 1.4], "half_extents": [0.001, 0.001]}
        for i in range(MAX_BODIES + 1)
    ]
    with pytest.raises(UploadError, match="at most"):
        scene_from_upload({"scene": scene})
