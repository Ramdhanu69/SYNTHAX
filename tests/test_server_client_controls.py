"""The client's controls and HUD: element ids, and the API calls the client makes."""

import re
from html.parser import HTMLParser

import pytest
from server_helpers import Live

from synthax.server.http_server import STATIC_DIR

CONTROLS = ["scene-select", "seed", "traffic-level", "driver", "policy-path", "start", "play", "pause", "step", "reset", "speed", "speed-value"]
HUD = ["hud-time", "hud-steps", "hud-speed", "hud-goal", "hud-clearance", "hud-min-clearance", "hud-return", "hud-collided", "hud-outcome"]


class Ids(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        self.ids += [v for k, v in attrs if k == "id"]


def test_required_ids_exist_once_and_the_script_uses_them():
    parser = Ids()
    parser.feed((STATIC_DIR / "index.html").read_text(encoding="utf-8"))
    for i in ["view", "status", *CONTROLS, *HUD]:
        assert parser.ids.count(i) == 1, i
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r'\$\("([a-z-]+)"\)', script)) | set(re.findall(r'getElementById\("([a-z-]+)"\)', script))
    assert set(CONTROLS + HUD) <= used
    assert used <= set(parser.ids), used - set(parser.ids)


@pytest.fixture
def live():
    server = Live(scenes_dir="scenes")
    yield server
    server.close()


def test_the_client_call_sequence(live):
    # boot: list scenes, load the first valid one, set the speed slider's value
    scenes = live.call("GET", "/api/scenes")[1]["scenes"]
    first = next(e for e in scenes if "error" not in e)
    status, view = live.call("POST", "/api/sessions", {"scene": first["id"], "seed": 0, "driver": "oracle"})
    assert status == 201
    sid = view["id"]
    assert live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "speed", "value": 1})[0] == 200
    # "Load scene" on the junction: delete the old session, create the new one with params
    assert live.call("DELETE", f"/api/sessions/{sid}")[0] == 200
    req = {"scene": "junction", "seed": 40000, "driver": "oracle", "params": {"seed": 40000, "traffic_level": 2}}
    status, view = live.call("POST", "/api/sessions", req)
    assert status == 201
    sid = view["id"]
    # the run buttons, the slider, the seed box, the traffic menu and the driver menu
    for command in (
        {"cmd": "play"},
        {"cmd": "pause"},
        {"cmd": "step", "n": 1},
        {"cmd": "speed", "value": 4},
        {"cmd": "seed", "seed": 40001},
        {"cmd": "traffic_level", "level": 1},
        {"cmd": "driver", "name": "random"},
        {"cmd": "reset"},
    ):
        status, body = live.call("POST", f"/api/sessions/{sid}/control", command)
        assert status == 200, (command, body)
    frame = body["frame"]
    assert frame["driver"] == "random" and frame["hud"]["traffic_level"] == 1 and frame["speed"] == 4.0
    for key in ("time", "steps", "speed", "goal_distance", "clearance", "min_clearance", "return", "collided_with", "success"):
        assert key in frame["hud"]
    # a policy file outside any policy folder is refused with a message the status line shows
    status, err = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "driver", "name": "policy:run/best_model.zip"})
    assert status == 400 and "policy" in err["error"]
