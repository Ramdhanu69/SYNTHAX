"""Extra junction bots through the server: the ``extra_bots`` parameter, frames and model drivers."""

import pytest
from server_helpers import Live
from test_server_models import mlp_bytes, upload

from synthax.models.policy_file import PolicyFile


@pytest.fixture
def live(tmp_path):
    policy = tmp_path / "policy.py"
    policy.write_text("def act(obs):\n    raise RuntimeError('wheel fell off')\n")
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", policy_file=PolicyFile(policy))
    yield server
    server.close()


def junction(bots, level=0, seed=40000):
    return {"scene": "junction", "seed": 0, "driver": "oracle", "params": {"seed": seed, "traffic_level": level, "extra_bots": bots}}


def test_bots_appear_in_frames_with_their_drivers(live):
    status, view = live.call("POST", "/api/sessions", junction(["path", "blank", "oracle"]))
    assert status == 201, view
    frame = view["frame"]
    assert [b["id"] for b in frame["bots"]] == ["extra1", "extra2", "extra3"]
    assert {b["id"]: b["driver"] for b in frame["bots"]} == {"extra1": "path", "extra2": "blank", "extra3": "oracle"}
    assert frame["bots"][1]["status"] == "waiting for a driver"
    vehicles = {v["id"]: v for v in frame["vehicles"]}
    assert vehicles["extra1"]["driver"] == "path" and vehicles["extra1"]["active"]
    assert "driver" not in vehicles["ego"]
    assert [a["id"] for a in view["scene"]["actors"]] == ["extra1", "extra2", "extra3"]
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 90})
    assert status == 200
    objects = [o for o in body["frame"]["objects"] if o["id"].startswith("extra")]
    assert objects and all(o["driver"] for o in objects)
    assert body["frame"]["bots"][0]["status"] in ("following the route", "slowing for a bend", "slowing for an obstacle ahead", "stopped, the route is blocked", "left the junction")


def test_no_bots_keeps_the_frame_and_scene_as_before(live):
    status, view = live.call("POST", "/api/sessions", {"scene": "junction", "params": {"seed": 40000, "traffic_level": 1}})
    assert status == 201
    assert view["frame"]["bots"] == []
    assert all("driver" not in v for v in view["frame"]["vehicles"])


def test_a_model_drives_a_bot_and_its_failure_stops_only_the_bot(live):
    status, body = upload(live, mlp_bytes(39, 2, "fits", bias=0.6))
    assert status == 201, body
    model = "model:" + body["model"]["id"]
    status, view = live.call("POST", "/api/sessions", junction([model, "model:policy-file"]))
    assert status == 201, view
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 30})
    assert status == 200
    bots = {b["id"]: b for b in body["frame"]["bots"]}
    assert bots["extra1"]["status"] == "driving"
    assert bots["extra2"]["status"].startswith("model error:") and "wheel fell off" in bots["extra2"]["status"]
    assert body["frame"]["driver_error"] is None
    moved = {v["id"]: v["pose"] for v in body["frame"]["vehicles"]}
    start = {v["id"]: v["pose"] for v in view["frame"]["vehicles"]}
    assert moved["extra1"] != start["extra1"]


@pytest.mark.parametrize(
    "bots, message",
    [
        (["path"] * 5, "at most 4"),
        (["walk"], "extra_bots[0]"),
        ("path", "list"),
        (["model:"], "extra_bots[0]"),
    ],
)
def test_bad_bot_lists_are_refused(live, bots, message):
    status, body = live.call("POST", "/api/sessions", junction(bots))
    assert status == 400 and message in body["error"], body


def test_an_unknown_model_bot_is_a_404(live):
    status, body = live.call("POST", "/api/sessions", junction(["model:npz:missing"]))
    assert status == 404 and "missing" in body["error"], body


def test_no_free_start_slot_is_refused_before_anything_changes(live):
    from synthax.scene.scenarios import generate_junction

    seed = next(s for s in range(40000, 40100) if len(generate_junction(s, 3).actors) == 6)
    status, body = live.call("POST", "/api/sessions", junction(["blank"] * 4, level=3, seed=seed))
    assert status == 400 and "no free start slot" in body["error"]
    status, view = live.call("POST", "/api/sessions", junction(["blank"] * 3, level=0, seed=seed))
    assert status == 201
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "traffic_level", "level": 3})
    assert status == 200, body  # three free slots stay at level 3
    status, view = live.call("POST", "/api/sessions", junction(["blank"] * 4, level=0, seed=seed))
    status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "traffic_level", "level": 3})
    assert status == 400 and "no free start slot" in body["error"]
    status, frame = live.call("GET", f"/api/sessions/{view['id']}")
    assert status == 200 and len(frame["frame"]["bots"]) == 4 and frame["frame"]["hud"]["traffic_level"] == 0
