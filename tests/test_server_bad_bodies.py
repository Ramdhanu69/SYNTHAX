"""Every POST route that reads a JSON body answers a bad one with a plain 400, never a 500."""

import json
import sys

import pytest
from server_helpers import Live

SID = "<session>"
NOT_JSON = [b"{", b"", b"\xff\xfe", b"NaN", b'{"x":Infinity}', b'{"a":1,"a":2}']
NOT_OBJECT = [b"[1,2]", b"null", b'"text"', b"123", b"true"]
JUNCTION = {"scene": "junction"}
# Bodies that are objects but have wrong types, unknown keys or missing fields, per route.
BAD_FIELDS = {
    "/api/scenes": [{}, {"scene": 5}, {"scene": {}}, {"png_base64": 5}, {"png_base64": "!!", "width_m": 5}, {"png_base64": "AAAA"},
                    {"png_base64": "AAAA", "width_m": "x"}],
    "/api/sessions": [{}, {"scene": 5}, {"scene": "nope"}, {**JUNCTION, "seed": "x"}, {**JUNCTION, "seed": -1}, {**JUNCTION, "seed": 1.5},
                      {**JUNCTION, "seed": True}, {**JUNCTION, "params": 5}, {**JUNCTION, "params": {"traffic_level": "x"}},
                      {**JUNCTION, "driver": 5}, {**JUNCTION, "driver": "nope"}, {**JUNCTION, "extra": 1}],
    f"/api/sessions/{SID}/control": [{}, {"cmd": 5}, {"cmd": "nope"}, {"cmd": "speed"}, {"cmd": "speed", "value": "x"},
                                     {"cmd": "seed", "value": "x"}, {"cmd": "driver"}, {"cmd": "driver", "value": 5},
                                     {"cmd": "traffic_level", "value": "x"}, {"command": "play"}],
    "/api/eval": [{}, {"models": 5}, {"models": []}, {"models": [5]}, {"models": ["zero"], "episodes": "x"}, {"models": ["zero"], "episodes": 0},
                  {"models": ["zero"], "seed_start": "x"}, {"models": ["zero"], "world": 5}, {"models": ["zero"], "scene": 5},
                  {"models": ["zero"], "map": 5}, {"models": ["zero"], "traffic_level": "x"}, {"models": ["zero"], "bogus": 1}],
    "/api/custom/load": [{}, {"document": 5}, {"document": {}}, {"document": {}, "driver": 5}, {"document": {}, "seed": "x"}, {"bogus": 1}],
    "/api/custom/saved": [{}, {"size": "x"}, {"name": 5}],
    "/api/train": [{}, {"total_timesteps": "x"}, {"total_timesteps": -1}, {"bogus": 1}],
    "/api/train/start": [{}, {"map": 5}, {"map": "../x"}, {"junction": "yes"}, {"junction": True, "total_timesteps": "x"},
                         {"junction": True, "n_envs": 99}, {"junction": True, "seed": "x"}, {"junction": True, "bogus": 1}],
}
# /api/custom/validate reports a readable document's problems as 200 {valid: false, errors}; only unreadable JSON is a 400.
VALIDATE = "/api/custom/validate"
BAD_DOCUMENTS = [{}, {"size": "x"}, {"size": [1, 2]}, {"obstacles": 5}]


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    root = tmp_path_factory.mktemp("bad_bodies")
    (root / "models").mkdir()
    harmless = [sys.executable, "-c", "pass"]  # nothing may start a real training
    server = Live(models_dir=root / "models", custom_dir=root / "maps", runs_dir=root / "runs", allow_train=True,
                  train_command=harmless, goal_train_command=harmless)
    server.sid = server.call("POST", "/api/sessions", JUNCTION)[1]["id"]
    yield server
    server.close()


def post(live, path, raw):
    status, _, data = live.request("POST", path.replace(SID, live.sid), raw=raw)
    return status, json.loads(data)


def assert_plain_400(status, body):
    assert status == 400, body
    message = body["error"]
    assert isinstance(message, str) and 3 < len(message) < 400
    assert not any(bad in message for bad in ("Traceback", "internal error", "NoneType", " object at 0x", "Error:"))


CASES = [(path, raw) for path in BAD_FIELDS for raw in NOT_JSON + NOT_OBJECT]
CASES += [(path, json.dumps(body).encode()) for path, bodies in BAD_FIELDS.items() for body in bodies]
CASES += [(VALIDATE, raw) for raw in NOT_JSON]


@pytest.mark.parametrize("path, raw", CASES, ids=[f"{p.split('/api/')[1][:24]}-{r[:26].decode('latin-1')}" for p, r in CASES])
def test_a_bad_body_is_a_plain_400(live, path, raw):
    assert_plain_400(*post(live, path, raw))


@pytest.mark.parametrize("raw", NOT_OBJECT + [json.dumps(b).encode() for b in BAD_DOCUMENTS], ids=lambda r: r[:20].decode())
def test_validate_lists_the_problems_of_a_bad_document(live, raw):
    status, body = post(live, VALIDATE, raw)
    assert status == 200 and body["valid"] is False and body["errors"]
    assert all(isinstance(e["message"], str) and e["message"] for e in body["errors"])
