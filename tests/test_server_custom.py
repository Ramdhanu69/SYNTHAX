"""``/api/custom/*``: validate, load and save editor documents, with bad input and traversal."""

import copy
import json
import re

import pytest
from server_helpers import Live

from synthax.server import custom_maps
from synthax.server.custom_maps import MAX_DOCUMENT

DOC = {
    "name": "Two boxes",
    "size": [8, 5],
    "obstacles": [{"kind": "box", "x": 4, "y": 1.2, "w": 1, "h": 1, "yaw": 0}],
    "start": [1, 2.5, 0],
    "goal": [7, 2.5],
    "route": [[4, 2.6]],
}


@pytest.fixture
def live(tmp_path):
    server = Live(scenes_dir="scenes", custom_dir=tmp_path / "maps")
    yield server
    server.close()


def test_validate(live):
    assert live.call("POST", "/api/custom/validate", DOC) == (200, {"valid": True, "errors": []})
    bad = dict(DOC, goal=[9, 2.5])
    status, body = live.call("POST", "/api/custom/validate", bad)
    assert status == 200 and body == {"valid": False, "errors": [{"where": "goal", "message": "outside the map"}]}


def test_load_starts_a_path_follower_session(live):
    status, body = live.call("POST", "/api/custom/load", {"document": DOC})
    assert status == 201 and body["scene_id"].startswith("upload:")
    assert body["scene"]["name"] == "custom: Two boxes" and body["frame"]["driver"] == "path"
    start = body["frame"]["hud"]["goal_distance"]
    status, step = live.call("POST", f"/api/sessions/{body['id']}/control", {"cmd": "step", "n": 60})
    assert status == 200 and step["frame"]["hud"]["goal_distance"] < start - 0.5
    again = live.call("POST", "/api/custom/load", {"document": DOC, "driver": "random", "seed": 3})[1]
    assert again["scene_id"] == body["scene_id"] and again["frame"]["driver"] == "random"


@pytest.mark.parametrize(
    "body, status, text",
    [
        ({"document": dict(DOC, start=[3.3, 1.2, 0])}, 400, "start: the car overlaps obstacles[0]"),
        ({"doc": DOC}, 400, "document"),
        ({"document": DOC, "extra": 1}, 400, "extra: unknown key"),
        ({"document": DOC, "driver": "nope"}, 400, "driver"),
        ({"document": DOC, "seed": -1}, 400, "seed"),
        ([1, 2], 400, "document"),
    ],
)
def test_load_refuses_bad_input(live, body, status, text):
    got, answer = live.call("POST", "/api/custom/load", body)
    assert got == status and text in answer["error"], answer


def test_save_list_and_open(live, tmp_path):
    assert live.call("GET", "/api/custom/saved") == (200, {"maps": []})
    status, body = live.call("POST", "/api/custom/saved", DOC)
    assert status == 201 and re.fullmatch(r"two-boxes-[0-9a-f]{8}\.json", body["file"])
    assert live.call("POST", "/api/custom/saved", copy.deepcopy(DOC))[1] == body  # same map, same file
    assert live.call("GET", "/api/custom/saved") == (200, {"maps": [{"file": body["file"], "name": "Two boxes"}]})
    status, opened = live.call("GET", f"/api/custom/saved?file={body['file']}")
    assert status == 200 and opened["document"] == DOC
    assert sorted(p.name for p in (tmp_path / "maps").iterdir()) == [body["file"]]


def test_save_refuses_invalid_and_too_many(live, monkeypatch):
    status, body = live.call("POST", "/api/custom/saved", dict(DOC, size=[100, 5]))
    assert status == 400 and body["errors"][0]["where"] == "size[0]"
    assert live.call("POST", "/api/custom/saved", DOC)[0] == 201
    monkeypatch.setattr(custom_maps, "MAX_SAVED", 1)
    status, body = live.call("POST", "/api/custom/saved", dict(DOC, name="other"))
    assert status == 409 and "too many saved maps" in body["error"]


@pytest.mark.parametrize(
    "name",
    ["../secret.json", "..%2Fsecret.json", "%2e%2e%2fsecret.json", "/etc/passwd", "C:%5Csecret.json", ".gitignore",
     "secret.json", "maps/../secret.json", ""],
)
def test_open_refuses_traversal(live, tmp_path, name):
    (tmp_path / "secret.json").write_text(json.dumps({"name": "secret"}))
    (tmp_path / "maps").mkdir(exist_ok=True)
    (tmp_path / "maps" / ".gitignore").write_text("*\n")
    status, body = live.call("GET", f"/api/custom/saved?file={name}")
    assert status == 404 and "secret" not in json.dumps(body)


def test_oversize_content_type_method_and_route(live):
    big = json.dumps(dict(DOC, name="x" * MAX_DOCUMENT)).encode()
    status, _, _ = live.request("POST", "/api/custom/validate", raw=big)
    assert status == 413
    status, _, _ = live.request("POST", "/api/custom/saved", raw=b"{}", headers={"Content-Type": "text/plain"})
    assert status == 415
    assert live.call("GET", "/api/custom/load")[0] == 405
    assert live.call("DELETE", "/api/custom/saved")[0] == 405
    assert live.call("GET", "/api/custom/nothing")[0] == 404
    assert live.call("GET", "/api/custom/saved?file=a.json&file=b.json")[0] == 400
