"""``GET /api/models``, ``POST /api/models/upload`` and ``model:<id>`` session drivers."""

import http.client
import tempfile
from pathlib import Path

import numpy as np
import pytest
from server_helpers import Live

from synthax.models.numpy_mlp import MAX_FILE, NumpyMLP
from synthax.models.policy_file import PolicyFile

JUNCTION = {"scene": "junction", "params": {"seed": 3, "traffic_level": 0}, "seed": 3}


def mlp_bytes(obs_dim=39, action_dim=2, name="tiny", bias=0.3):
    manifest = {
        "name": name, "env_id": "Synthax-Junction-v0", "obs_dim": obs_dim, "action_dim": action_dim,
        "action_low": [-1.0] * action_dim, "action_high": [1.0] * action_dim, "obs_norm": None,
        "created": "2026-12-01T10:00:00+00:00", "source": "numpy",
    }
    layers = [(np.zeros((obs_dim, 4)), np.zeros(4)), (np.zeros((4, action_dim)), np.full(action_dim, bias))]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "m.npz"
        NumpyMLP(manifest, layers, "tanh").save(path)
        return path.read_bytes()


@pytest.fixture
def live(tmp_path):
    policy = tmp_path / "policy.py"
    policy.write_text("n = 0\ndef reset():\n    global n\n    n = 0\ndef act(obs):\n    global n\n    n += 1\n"
                      "    if n > 3:\n        raise RuntimeError('wheel fell off')\n    return [0.0, 0.5]\n")
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", policy_file=PolicyFile(policy))
    yield server
    server.close()


def upload(live, data, filename="mine.npz", ctype="application/octet-stream"):
    return live.call("POST", f"/api/models/upload?filename={filename}", raw=data, headers={"Content-Type": ctype})


def test_listing_with_compatibility(live, tmp_path):
    status, body = upload(live, mlp_bytes(39, 2, "fits"))
    assert status == 201 and body["id"].startswith("npz:upload-") and body["model"]["name"] == "fits"
    assert upload(live, mlp_bytes(23, 2, "old"))[0] == 201
    status, body = live.call("GET", "/api/models")
    assert status == 200 and body["scene"] == "junction" and (body["obs_dim"], body["action_dim"]) == (39, 2)
    models = {m["name"]: m for m in body["models"]}
    assert [m["id"] for m in body["models"][:5]] == ["oracle", "random", "zero", "path", "policy-file"]
    assert models["fits"]["compatible"] and models["oracle"]["compatible"] and models["policy.py"]["compatible"]
    assert not models["old"]["compatible"] and "observes 23 values" in models["old"]["reason"]
    status, body = live.call("GET", "/api/models?scene=level")
    models = {m["name"]: m for m in body["models"]}
    assert status == 200 and not models["oracle"]["compatible"] and not models["fits"]["compatible"]


@pytest.mark.parametrize(
    "path, status, needle",
    [
        ("/api/models?scene=nope", 400, "unknown id"),
        ("/api/models?other=1", 400, "unknown query parameter"),
        ("/api/models?scene=junction&scene=level", 400, "given twice"),
    ],
)
def test_listing_rejects_bad_queries(live, path, status, needle):
    got, body = live.call("GET", path)
    assert got == status and needle in body["error"]
    assert live.call("POST", "/api/models", {})[0] == 405
    assert live.call("GET", "/api/models/upload")[0] == 405


def test_uploads_are_saved_under_generated_names(live, tmp_path):
    status, body = upload(live, mlp_bytes(), filename="my%20model%20(1).npz")
    assert status == 201
    files = sorted(p.name for p in (tmp_path / "models").iterdir())
    assert files == [".gitignore", body["id"][4:] + ".npz"]


@pytest.mark.parametrize("filename", ["..%2F..%2Fevil.npz", "../evil.npz", "..%5Cevil.npz", "evil.npz%00.txt", "model.zip", "", "x.NPZ.py"])
def test_names_that_are_not_plain_npz_names_are_refused(live, tmp_path, filename):
    status, body = upload(live, mlp_bytes(), filename=filename)
    assert status == 400 and "filename" in body["error"]
    assert not list(tmp_path.rglob("*.npz")) and not Path("evil.npz").exists()


def test_bad_uploads(live, tmp_path):
    status, body = upload(live, b"PK\x03\x04 not really a zip")
    assert status == 400 and "not a readable" in body["error"]
    status, body = upload(live, mlp_bytes(obs_dim=3)[:-10])
    assert status == 400
    assert upload(live, mlp_bytes(), ctype="application/json")[0] == 415
    status, body = live.call("POST", "/api/models/upload?filename=a.npz", raw=b"", headers={"Content-Type": "application/octet-stream"})
    assert status == 400 and "magic" in body["error"]
    assert not list((tmp_path / "models").glob("*.npz"))


def test_oversized_uploads_are_refused_before_reading(live):
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.putrequest("POST", "/api/models/upload?filename=big.npz")
    conn.putheader("Content-Type", "application/octet-stream")
    conn.putheader("Content-Length", str(MAX_FILE + 1))
    conn.endheaders()
    resp = conn.getresponse()
    assert resp.status == 413 and b"at most" in resp.read()
    conn.close()


def test_sessions_driven_by_built_in_models(live):
    status, view = live.call("POST", "/api/sessions", {**JUNCTION, "driver": "model:oracle"})
    assert status == 201 and view["frame"]["driver"] == "model:oracle"
    sid = view["id"]
    status, out = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 5})
    assert status == 200 and out["frame"]["step"] == 5 and out["frame"]["driver_status"] == "approaching"
    assert out["frame"]["driver_error"] is None
    for name in ("model:random", "model:zero"):
        status, out = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "driver", "name": name})
        assert status == 200 and out["frame"]["driver"] == name


def test_sessions_driven_by_an_uploaded_mlp(live):
    mid = upload(live, mlp_bytes(bias=0.3))[1]["id"]
    status, view = live.call("POST", "/api/sessions", {**JUNCTION, "driver": f"model:{mid}"})
    assert status == 201
    status, out = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 3})
    assert status == 200 and out["frame"]["ego"]["action"] == pytest.approx([0.3, 0.3])
    old = upload(live, mlp_bytes(obs_dim=23))[1]["id"]
    status, body = live.call("POST", "/api/sessions", {**JUNCTION, "driver": f"model:{old}"})
    assert status == 400 and "does not fit" in body["error"]
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "driver", "name": f"model:{old}"})
    assert status == 400 and "observes 23" in body["error"]
    for unknown in ("model:npz:../x", "model:nope", "model:"):  # ids that name no file, whatever they look like
        status, body = live.call("POST", "/api/sessions", {**JUNCTION, "driver": unknown})
        assert status == 404 and "model" in body["error"]


def test_a_failing_model_pauses_the_session_with_a_message(live):
    status, view = live.call("POST", "/api/sessions", {**JUNCTION, "driver": "model:policy-file"})
    sid = view["id"]
    assert live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "play"})[0] == 200
    status, out = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 10})
    frame = out["frame"]
    assert status == 200 and frame["step"] == 3 and not frame["running"]
    assert "RuntimeError: wheel fell off" in frame["driver_error"] and frame["driver_status"].startswith("model error:")
    assert live.call("GET", "/api/scenes")[0] == 200  # the server carries on
    status, out = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "reset"})
    assert out["frame"]["driver_error"] is None  # reset clears it (and the file's own reset restarts its count)
    status, out = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 2})
    assert out["frame"]["step"] == 2 and out["frame"]["driver_error"] is None


def test_without_a_policy_file_the_id_is_refused(tmp_path):
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "m")
    try:
        status, body = server.call("POST", "/api/sessions", {**JUNCTION, "driver": "model:policy-file"})
        assert status == 400 and "--policy-file" in body["error"]
        assert "policy-file" not in [m["id"] for m in server.call("GET", "/api/models")[1]["models"]]
    finally:
        server.close()
