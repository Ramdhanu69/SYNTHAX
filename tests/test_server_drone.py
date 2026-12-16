"""Drone sessions over the JSON API and the stream: autopilot, random and model drivers, frames, controls."""

import http.client
import json
import tempfile
from pathlib import Path

import numpy as np
import pytest
from server_helpers import Live

from synthax.drone.env import OBS_SIZE
from synthax.models.numpy_mlp import NumpyMLP

FIELD = {"scene": "drone", "params": {"scene": "field_easy"}, "seed": 2, "driver": "autopilot"}


def mlp_bytes(obs_dim, action_dim, env_id="Synthax-Drone-v0", name="tiny", **extra):
    manifest = {
        "name": name, "env_id": env_id, "obs_dim": obs_dim, "action_dim": action_dim,
        "action_low": [-1.0] * action_dim, "action_high": [1.0] * action_dim, "obs_norm": None,
        "created": "2026-12-06T10:00:00+00:00", "source": "numpy", **extra,
    }
    layers = [(np.zeros((obs_dim, 4)), np.zeros(4)), (np.zeros((4, action_dim)), np.zeros(action_dim))]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "m.npz"
        NumpyMLP(manifest, layers, "tanh").save(path)
        return path.read_bytes()


@pytest.fixture
def live(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    (models / "fits.npz").write_bytes(mlp_bytes(OBS_SIZE, 4))
    (models / "carbot.npz").write_bytes(mlp_bytes(24, 2, env_id="Synthax-Goal-v0"))
    server = Live(scenes_dir="scenes", models_dir=models)
    yield server
    server.close()


def control(live, sid, **command):
    return live.call("POST", f"/api/sessions/{sid}/control", command)


def test_the_autopilot_flies_a_field_through_the_api(live):
    status, body = live.call("POST", "/api/sessions", FIELD)
    assert status == 201 and body["scene"]["drone"]["kind"] == "field"
    sid, frame = body["id"], body["frame"]
    assert frame["kind"] == "drone" and frame["driver_status"] == "taking off" and frame["step"] == 0
    assert frame["boxes"] and set(frame["boxes"][0]) == {"id", "kind", "center", "half", "z0", "z1"}
    assert len(frame["path"]) > 10 and frame["path"][-1] == frame["goal"]["position"]
    seen = {frame["driver_status"]}
    for _ in range(40):
        status, body = control(live, sid, cmd="step", n=15)
        assert status == 200
        frame = body["frame"]
        seen.add(frame["driver_status"])
        if frame["done"]:
            break
    assert frame["hud"]["success"] and frame["driver_status"] == "arrived", frame["driver_status"]
    assert {"flying to the goal", "landing"} <= seen
    drone = frame["drone"]
    assert set(drone) == {"position", "attitude", "velocity", "speed", "altitude", "action"}
    assert drone["altitude"] == drone["position"][2] and frame["hud"]["min_clearance"] > 0.17
    status, trace = live.call("GET", f"/api/sessions/{sid}/trace")
    assert status == 200 and len(trace["frames"]) == frame["step"] + 1


def test_frames_stream_and_the_seed_flies_a_new_layout(live):
    _, body = live.call("POST", "/api/sessions", {**FIELD, "params": {"scene": "tunnel"}})
    sid, first = body["id"], body["frame"]
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.request("GET", f"/api/sessions/{sid}/stream")
    resp = conn.getresponse()
    assert resp.status == 200 and resp.headers["Content-Type"].startswith("text/event-stream")
    line = resp.fp.readline().decode()
    while not line.startswith("data: "):
        line = resp.fp.readline().decode()
    assert json.loads(line[6:])["kind"] == "drone"
    conn.close()
    status, body = control(live, sid, cmd="seed", seed=9)
    assert status == 200 and body["frame"]["seed"] == 9 and body["frame"]["hud"]["level_seed"] == 9
    assert body["frame"]["boxes"] != first["boxes"]
    status, body = control(live, sid, cmd="traffic_level", level=1)
    assert status == 400


def test_random_and_fitting_models_fly_misfits_are_refused(live):
    _, body = live.call("POST", "/api/sessions", {**FIELD, "driver": "random"})
    sid = body["id"]
    status, body = control(live, sid, cmd="step", n=30)
    assert status == 200 and body["frame"]["path"] == [] and body["frame"]["step"] > 0
    status, body = control(live, sid, cmd="driver", name="model:npz:fits")
    assert status == 200 and body["frame"]["driver"] == "model:npz:fits"
    status, body = control(live, sid, cmd="driver", name="model:npz:carbot")
    assert status == 400 and "drives cars only" in body["error"]
    status, body = live.call("POST", "/api/sessions", {**FIELD, "driver": "model:npz:carbot"})
    assert status == 400 and "drives cars only" in body["error"]
    for bad in ("oracle", "path", "model:oracle"):
        status, body = control(live, sid, cmd="driver", name=bad)
        assert status == 400, bad
    status, body = control(live, sid, cmd="driver", name="model:nope")
    assert status == 404 and "unknown id" in body["error"]
    status, body = live.call("GET", "/api/models?scene=drone")
    fit = {m["id"]: m["compatible"] for m in body["models"]}
    assert status == 200 and body["obs_dim"] == OBS_SIZE and body["action_dim"] == 4
    assert fit["npz:fits"] and not fit["npz:carbot"] and fit["random"] and not fit["oracle"]


def test_a_trained_drone_model_is_listed_with_its_sidecar_and_flies(live, tmp_path):
    # What the Drone screen's picker reads (droneconsole.js isDroneModel): env id, obs size and stage.
    (tmp_path / "models" / "drone_run.npz").write_bytes(mlp_bytes(OBS_SIZE, 4, name="drone drone_run"))
    record = {"model": "drone_run.npz", "env_id": "Synthax-Drone-v0", "obs_dim": OBS_SIZE, "seed": 0, "steps": 4096,
              "stage": "d2", "stage_success": 0.7}
    (tmp_path / "models" / "drone_run.json").write_text(json.dumps(record))
    status, body = live.call("GET", "/api/models?scene=drone")
    entry = next(m for m in body["models"] if m["id"] == "npz:drone_run")
    assert status == 200 and entry["compatible"] and entry["manifest"]["obs_dim"] == OBS_SIZE
    assert entry["record"]["env_id"] == "Synthax-Drone-v0" and entry["record"]["stage"] == "d2"
    assert "record" not in next(m for m in body["models"] if m["id"] == "npz:fits")
    status, body = live.call("POST", "/api/sessions", {**FIELD, "driver": "model:npz:drone_run"})
    assert status == 201
    status, body = control(live, body["id"], cmd="step", n=10)
    assert status == 200 and body["frame"]["step"] == 10 and body["frame"]["driver"] == "model:npz:drone_run"


def test_bad_drone_requests_are_refused(live):
    for request in (
        {**FIELD, "params": {"scene": "moon"}},
        {**FIELD, "params": {"scene": "tunnel", "density": 2}},
        {**FIELD, "driver": "oracle"},
    ):
        status, body = live.call("POST", "/api/sessions", request)
        assert status == 400 and body["error"], request


def test_car_sessions_refuse_the_autopilot(live):
    status, body = live.call("POST", "/api/sessions", {"scene": "junction", "driver": "autopilot"})
    assert status == 400 and "autopilot" in body["error"]


@pytest.mark.parametrize("name", ["drone3d", "droneconsole", "droneview"])
def test_the_drone_modules_are_served_as_javascript(live, name):
    status, headers, body = live.request("GET", f"/static/js/{name}.js")
    assert status == 200 and headers["Content-Type"] == "text/javascript; charset=utf-8" and body.startswith(b"//")
    assert headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "path", ["/static/js/../js/drone3d.js", "/static/js/%2e%2e/droneview.js", "/static/js/drone3d.js%00.html", "/static/js/drone/droneview.js", "/static/js/droneconsole.mjs"],
)
def test_traversal_to_the_drone_modules_is_refused(live, path):
    assert live.request("GET", path)[0] == 404


def test_a_model_that_never_takes_off_is_said_to_be_on_the_floor_not_flying(live):
    # All-zero weights: zero thrust offset is exact hover, so the drone rests on its start, as a barely trained model does.
    status, body = live.call("POST", "/api/sessions", {**FIELD, "driver": "model:npz:fits"})
    assert status == 201
    sid = body["id"]
    frame = control(live, sid, cmd="step", n=90)[1]["frame"]
    assert frame["drone"]["altitude"] < 0.1 and not frame["done"]
    assert frame["driver_status"] == "sitting on the floor: it has not taken off"
    while not frame["done"]:
        frame = control(live, sid, cmd="step", n=900)[1]["frame"]
    assert frame["driver_status"] == "out of time without leaving the floor"
