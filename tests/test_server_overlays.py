"""Static demo-view overlays in the scene payload."""

import json

import pytest

from synthax.scene import load_scene
from synthax.scene.scenarios import generate_junction
from synthax.server.frames import overlays, scene_payload


def test_junction_overlays_come_from_the_scene():
    scene = generate_junction(40003, 1)
    o = overlays(scene)
    route = next(p for p in scene.paths if p.id == "ego_route")
    assert len(o["route"]) == len(route.points)
    for got, want in zip(o["route"], route.points):
        assert got == pytest.approx(list(want), abs=1e-4)
    assert o["stop_line"] == scene.metadata["stop_line"]
    assert o["zone"] == scene.metadata["zone"]
    assert o["intent"] == scene.metadata["intent"] in ("straight", "left", "right")
    assert len(o["lanes"]) == 8 and all(len(lane) >= 2 for lane in o["lanes"])
    # The stop line crosses the ego's lane at the zone's south edge.
    assert o["stop_line"][0][1] == o["stop_line"][1][1] == o["zone"][0][1]


def test_scene_without_routes_runs_start_to_goal():
    scene = load_scene("scenes/two_rooms.json")
    o = overlays(scene)
    assert o["route"] == [list(scene.ego.pose[:2]), list(scene.ego.goal.position)]
    assert o["stop_line"] is None and o["zone"] is None and o["intent"] is None and o["lanes"] == []


def test_payload_carries_json_safe_overlays():
    payload = scene_payload(generate_junction(40000, 2, None))
    text = json.dumps(payload, allow_nan=False)
    assert json.loads(text)["overlays"] == payload["overlays"]
