"""``GET /api/sessions/<id>/trace``: the episode as a ``synthax.sim.trace`` file, round trip."""

import json
import re

import numpy as np
import pytest
from server_helpers import Live

from synthax.env import EnvConfig
from synthax.scene import load_scene
from synthax.server.http_server import STATIC_DIR
from synthax.sim import FixedSceneSource, SceneEnv
from synthax.sim.trace import TraceRecorder, load_trace


@pytest.fixture
def live():
    server = Live(scenes_dir="scenes")
    yield server
    server.close()


def direct_trace(steps, seed):
    """The same episode recorded straight from the environment, as scene_demo would."""
    env = SceneEnv(FixedSceneSource(load_scene("scenes/two_rooms.json")), EnvConfig())
    obs, info = env.reset(seed=seed, options={"level_seed": 0})
    rec = TraceRecorder(env.scene.name, 1.0 / env.config.control_hz)
    rec.record(env.world.snapshot(), info)
    rng = np.random.default_rng(seed)
    for _ in range(steps):
        obs, _, terminated, truncated, info = env.step(rng.uniform(-1.0, 1.0, size=2).astype(np.float32))
        rec.record(env.world.snapshot(), info)
        if terminated or truncated:
            break
    env.close()
    return json.loads(json.dumps(rec.to_dict()))


def test_trace_round_trip(live, tmp_path):
    sid = live.call("POST", "/api/sessions", {"scene": "file:two_rooms", "seed": 4, "driver": "random"})[1]["id"]
    poses = {}
    for _ in range(3):
        frame = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 10})[1]["frame"]
        poses[frame["step"]] = {v["id"]: v["pose"] for v in frame["vehicles"]}
    status, headers, data = live.request("GET", f"/api/sessions/{sid}/trace")
    assert status == 200 and headers["Content-Type"].startswith("application/json")
    assert re.fullmatch(r'attachment; filename="two_rooms_seed4_trace\.json"', headers["Content-Disposition"])
    path = tmp_path / "trace.json"
    path.write_bytes(data)
    trace = load_trace(path)
    assert trace["scene"] == "two_rooms" and trace["dt"] == pytest.approx(1 / 30)
    assert [f["step"] for f in trace["frames"]] == list(range(31))
    for step, at in poses.items():
        for vid, pose in at.items():
            assert trace["frames"][step]["poses"][vid] == pytest.approx(pose, abs=1e-4)
    assert trace == direct_trace(30, 4)


def test_reset_starts_a_new_trace_and_events_are_kept(live):
    sid = live.call("POST", "/api/sessions", {"scene": "file:corridor", "driver": "oracle"})[1]["id"]
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 3000})
    trace = json.loads(live.request("GET", f"/api/sessions/{sid}/trace")[2])
    assert {"type": "goal"} in trace["frames"][-1]["events"]
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "reset"})
    trace = json.loads(live.request("GET", f"/api/sessions/{sid}/trace")[2])
    assert len(trace["frames"]) == 1
    assert live.call("POST", f"/api/sessions/{sid}/trace", {})[0] == 405


def test_the_client_can_replay_trace_files():
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for i in ("trace-download", "trace-file", "trace-play", "trace-stop", "trace-info"):
        assert f'id="{i}"' in html and f'$("{i}")' in script
    assert '"/trace"' in script and "dt,frames,scene" in script  # same key check as load_trace
