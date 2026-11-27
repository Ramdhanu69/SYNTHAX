"""``synthax.server.frames``: JSON-safe, finite, deterministic frames."""

import json
import math

import numpy as np
import pytest

from synthax.scene import load_scene
from synthax.server.frames import make_frame, scene_payload
from synthax.server.session import JunctionSpec, SimSession


def random_driver(env, seed):
    rng = np.random.default_rng(seed)
    return lambda obs: rng.uniform(-1.0, 1.0, size=env.action_space.shape).astype(np.float32)


def _numbers(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _numbers(v)
    elif isinstance(x, list):
        for v in x:
            yield from _numbers(v)
    elif isinstance(x, float):
        yield x


@pytest.fixture(scope="module")
def two_rooms():
    return load_scene("scenes/two_rooms.json")


def test_frame_round_trips_through_json_with_finite_numbers(two_rooms):
    s = SimSession(two_rooms, seed=0, driver=random_driver)
    s.step(20)
    frame = make_frame(s)
    text = json.dumps(frame, allow_nan=False)
    assert json.loads(text) == frame
    assert all(math.isfinite(v) for v in _numbers(frame))
    assert frame["step"] == 20 and frame["time"] == pytest.approx(20 / 30, abs=1e-4)
    assert [v["id"] for v in frame["vehicles"]][0] == "ego"
    assert len(frame["lidar"]) == s.env.config.lidar_beams
    hud = frame["hud"]
    for key in ("speed", "goal_distance", "time", "collided_with", "min_clearance", "clearance"):
        assert key in hud
    assert 0.0 <= hud["min_clearance"] <= hud["clearance"] <= 6.0
    s.close()


def test_lidar_segments_start_at_the_ego_and_stay_in_range(two_rooms):
    s = SimSession(two_rooms, seed=0)
    frame = make_frame(s)
    x, y, _ = frame["ego"]["pose"]
    for x0, y0, x1, y1 in frame["lidar"]:
        assert (x0, y0) == (x, y)
        assert math.hypot(x1 - x0, y1 - y0) <= s.env.config.lidar_range + 1e-3
    s.close()


def test_frames_are_deterministic(two_rooms):
    frames = []
    for _ in range(2):
        s = SimSession(two_rooms, seed=7, driver=random_driver)
        s.step(15)
        frames.append(json.dumps(make_frame(s), sort_keys=True))
        s.close()
    assert frames[0] == frames[1]


def test_junction_frame_has_traffic_and_intent():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=2), seed=1)
    s.step(5)
    frame = make_frame(s)
    assert frame["hud"]["traffic_level"] == 2 and frame["hud"]["intent"] in ("straight", "left", "right")
    assert sum(v["kind"] == "actor" for v in frame["vehicles"]) >= 3
    json.dumps(frame, allow_nan=False)
    s.close()


def test_scene_payload_lists_walls_first(two_rooms):
    payload = scene_payload(two_rooms)
    json.dumps(payload, allow_nan=False)
    assert [o["id"] for o in payload["obstacles"][:4]] == ["wall_top", "wall_bottom", "wall_right", "wall_left"]
    assert len(payload["obstacles"]) == 4 + len(two_rooms.obstacles)


def test_junction_clearance_counts_traffic_like_the_environment():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=2), seed=1)
    for _ in range(6):
        s.step(20)
        hud = make_frame(s)["hud"]
        assert hud["min_clearance"] <= hud["clearance"] + 1e-4
        assert hud["clearance"] == pytest.approx(s.env.clearance(), abs=1e-4)
    s.close()
