"""Size limits on every route that takes a body: too big is refused from the header alone."""

import http.client
import sys

import pytest
from server_helpers import Live

from synthax.server.http_server import MAX_BODY, MAX_DOCUMENT, MAX_MODEL_FILE

JSON = "application/json"
BINARY = "application/octet-stream"
# (path, content type, the most the route reads)
BODY_ROUTES = [
    ("/api/scenes", JSON, MAX_BODY),
    ("/api/sessions", JSON, MAX_BODY),
    ("/api/sessions/<session>/control", JSON, MAX_BODY),
    ("/api/eval", JSON, MAX_BODY),
    ("/api/custom/validate", JSON, MAX_DOCUMENT),
    ("/api/custom/load", JSON, MAX_DOCUMENT),
    ("/api/custom/saved", JSON, MAX_DOCUMENT),
    ("/api/train", JSON, MAX_BODY),
    ("/api/train/start", JSON, MAX_BODY),
    ("/api/models/upload?filename=big.npz", BINARY, MAX_MODEL_FILE),
]


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    root = tmp_path_factory.mktemp("limits")
    (root / "models").mkdir()
    harmless = [sys.executable, "-c", "pass"]  # nothing may start a real training
    server = Live(models_dir=root / "models", custom_dir=root / "maps", runs_dir=root / "runs", allow_train=True,
                  train_command=harmless, goal_train_command=harmless)
    server.sid = server.call("POST", "/api/sessions", {"scene": "junction"})[1]["id"]
    yield server
    server.close()


def declare(live, path, content_type, length):
    """POST that declares ``length`` bytes and sends none, so the answer can only come from the header."""
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.putrequest("POST", path.replace("<session>", live.sid), skip_host=True)
    conn.putheader("Host", f"127.0.0.1:{live.server.port}")
    conn.putheader("Content-Type", content_type)
    conn.putheader("Content-Length", str(length))
    conn.endheaders()
    resp = conn.getresponse()
    out = resp.status, resp.read()
    conn.close()
    return out


@pytest.mark.parametrize("path, content_type, limit", BODY_ROUTES, ids=[r[0].split("?")[0] for r in BODY_ROUTES])
def test_a_body_over_the_limit_is_refused_unread(live, path, content_type, limit):
    status, body = declare(live, path, content_type, limit + 1)
    assert status == 413 and b"too large" in body


LONG = "x" * 100_000
LONG_STRINGS = [  # (route, body): a string far longer than any name, id or key, in every place a route reads one
    ("/api/scenes", {"png_base64": LONG, "width_m": 5}),
    ("/api/sessions", {"scene": LONG}),
    ("/api/sessions", {"scene": "junction", "driver": LONG}),
    ("/api/sessions", {"scene": "junction", "params": {"traffic_level": LONG}}),
    ("/api/sessions/<session>/control", {"cmd": LONG}),
    ("/api/sessions/<session>/control", {"cmd": "driver", "value": LONG}),
    ("/api/eval", {"models": [LONG]}),
    ("/api/eval", {"models": ["zero"], "scene": LONG}),
    ("/api/eval", {"models": ["zero"], "map": LONG}),
    ("/api/custom/validate", {"name": LONG}),
    ("/api/custom/validate", {LONG: 1}),
    ("/api/custom/validate", {"obstacles": [{LONG: 1}]}),
    ("/api/custom/load", {"document": {LONG: 1}}),
    ("/api/custom/saved", {LONG: 1}),
    ("/api/train", {LONG: 1}),
    ("/api/train/start", {"map": LONG}),
    ("/api/train/start", {LONG: 1}),
]


@pytest.mark.parametrize("path, body", LONG_STRINGS, ids=[f"{p.split('/api/')[1]}-{list(b)[0][:10]}" for p, b in LONG_STRINGS])
def test_an_over_long_string_is_refused_without_being_echoed_back(live, path, body):
    status, _, data = live.request("POST", path.replace("<session>", live.sid), body)
    assert status in (200, 400, 404) and len(data) < 2000


@pytest.mark.parametrize("path, content_type, limit", BODY_ROUTES, ids=[r[0].split("?")[0] for r in BODY_ROUTES])
def test_a_body_at_the_limit_is_not_refused_for_its_size(live, path, content_type, limit):
    # Nothing follows the header, so the server times out reading; send an exact-size body only to the small routes.
    if limit > 4 * 1024 * 1024:
        pytest.skip("an exact-size body here is as big as the model upload cap")
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=30)
    conn.request("POST", path.replace("<session>", live.sid), body=b" " * limit, headers={"Content-Type": content_type})
    resp = conn.getresponse()
    resp.read()
    conn.close()
    assert resp.status != 413
