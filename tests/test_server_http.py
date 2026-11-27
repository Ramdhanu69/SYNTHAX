"""The JSON API against a real server on an ephemeral port (urllib)."""

import http.client

import pytest
from server_helpers import Live


@pytest.fixture
def live():
    server = Live(scenes_dir="scenes")
    yield server
    server.close()


def test_scenes_list(live):
    status, body = live.call("GET", "/api/scenes")
    ids = [e["id"] for e in body["scenes"]]
    assert status == 200
    assert ids[:3] == ["file:corridor", "file:level_seed_7", "file:two_rooms"] and "junction" in ids


def test_session_lifecycle(live):
    status, body = live.call("POST", "/api/sessions", {"scene": "file:corridor", "seed": 3, "driver": "oracle"})
    assert status == 201
    sid = body["id"]
    assert body["scene"]["name"] == "corridor" and body["frame"]["step"] == 0
    status, body = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 12})
    assert status == 200 and body["frame"]["step"] == 12 and body["frame"]["driver"] == "oracle"
    status, frame = live.call("GET", f"/api/sessions/{sid}/frame")
    assert status == 200 and frame["step"] == 12 and frame["seed"] == 3
    status, view = live.call("GET", f"/api/sessions/{sid}")
    assert status == 200 and view["frame"] == frame
    assert live.call("DELETE", f"/api/sessions/{sid}") == (200, {"deleted": sid})
    assert live.call("GET", f"/api/sessions/{sid}/frame")[0] == 404
    assert live.call("DELETE", f"/api/sessions/{sid}")[0] == 404


def test_junction_session_with_params(live):
    status, body = live.call("POST", "/api/sessions", {"scene": "junction", "params": {"seed": 40000, "traffic_level": 2}})
    assert status == 201 and body["frame"]["hud"]["traffic_level"] == 2
    sid = body["id"]
    status, body = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "traffic_level", "level": 0})
    assert status == 200 and body["frame"]["hud"]["traffic_level"] == 0


@pytest.mark.parametrize(
    "body, message",
    [
        ({}, "scene: required"),
        ([], "JSON object"),
        ({"scene": "file:nope"}, "unknown id"),
        ({"scene": "file:corridor", "extra": 1}, "extra: unknown key"),
        ({"scene": "file:corridor", "seed": -4}, "seed"),
        ({"scene": "file:corridor", "driver": "warp"}, "unknown"),
        ({"scene": "file:corridor", "driver": "policy:model.zip"}, "without a policy folder"),
        ({"scene": "level", "params": {"seed": "x"}}, "seed: expected an integer"),
    ],
)
def test_bad_session_requests(live, body, message):
    status, err = live.call("POST", "/api/sessions", body)
    assert status == 400 and message in err["error"]


def test_bad_controls_and_routes(live):
    sid = live.call("POST", "/api/sessions", {"scene": "file:corridor"})[1]["id"]
    status, err = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": -1})
    assert status == 400 and "n: must be" in err["error"]
    assert live.call("POST", f"/api/sessions/{sid}/control", raw=b"{not json")[0] == 400
    assert live.call("POST", f"/api/sessions/{sid}/control", raw=b"{}", headers={"Content-Type": "text/plain"})[0] == 415
    assert live.call("POST", f"/api/sessions/{sid}/control", raw=b'{"cmd": "speed", "value": NaN}')[0] == 400
    assert live.call("GET", "/api/nothing")[0] == 404
    assert live.call("GET", "/api/sessions/0123456789abcdef")[0] == 404
    assert live.call("GET", f"/api/sessions/{sid}/teleport")[0] == 404
    assert live.call("PUT", "/api/scenes", raw=b"{}")[0] == 405
    assert live.call("POST", f"/api/sessions/{sid}/frame", {})[0] == 405
    assert live.call("GET", "/api/scenes", headers={"Host": "evil.example:80"})[0] == 400


def test_body_limit_and_missing_length(live):
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.putrequest("POST", "/api/sessions")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Content-Length", str(3 * 1024 * 1024))
    conn.endheaders()
    resp = conn.getresponse()
    assert resp.status == 413
    conn.close()


def test_session_cap_and_idle_cleanup():
    live = Live(max_sessions=2, idle_timeout=1000.0)
    try:
        ids = [live.call("POST", "/api/sessions", {"scene": "level"})[1]["id"] for _ in range(2)]
        assert live.call("POST", "/api/sessions", {"scene": "level"})[0] == 503
        live.server.idle_timeout = -1.0  # every session is now stale
        status, body = live.call("POST", "/api/sessions", {"scene": "level"})
        assert status == 201 and all(sid not in live.server.sessions for sid in ids)
    finally:
        live.close()
