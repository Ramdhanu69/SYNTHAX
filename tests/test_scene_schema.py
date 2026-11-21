"""Scene schema: dict round trip, parsing rules and the boundary walls."""

import copy

import pytest

from synthax.engine import WALL_HEIGHT, generate_level
from synthax.engine.levels import WALL_THICKNESS
from synthax.scene import schema
from synthax.scene.schema import Scene, SceneError

DOC = {
    "format": "synthax-scene",
    "version": 1,
    "name": "t",
    "description": "",
    "bounds": {"min": [-5.0, -5.0], "max": [5.0, 5.0], "walls": True},
    "obstacles": [
        {"id": "o1", "shape": "box", "center": [0.0, 1.0], "half_extents": [0.5, 0.3], "yaw": 0.4, "height": 0.5, "tag": "wall"},
        {"id": "o2", "shape": "cylinder", "center": [2.0, 2.0], "radius": 0.2, "height": 0.5, "tag": "pole"},
    ],
    "ego": {
        "vehicle": {"type": "diffdrive", "params": {}},
        "pose": [-4.0, 0.0, 0.0],
        "goal": {"position": [4.0, 0.0], "radius": 0.4},
    },
    "actors": [
        {
            "id": "a1",
            "vehicle": {"type": "diffdrive", "params": {}},
            "pose": [0.0, -3.0, 1.5],
            "behavior": {
                "type": "waypoints",
                "points": [[0.0, 3.0]],
                "speed": 0.6,
                "loop": False,
                "on_finish": "stop",
                "start_delay": 0.0,
                "follow_gap": 0.0,
            },
        }
    ],
    "paths": [{"id": "p1", "kind": "lane", "points": [[0.0, -3.0], [0.0, 3.0]], "width": 0.5}],
    "metadata": {"k": [1, 2.5, None, "x"]},
}


def test_dict_round_trip():
    scene = Scene.from_dict(DOC)
    assert scene.to_dict() == DOC
    assert Scene.from_dict(scene.to_dict()) == scene


def test_constants_match_engine():
    assert schema.WALL_THICKNESS == WALL_THICKNESS
    assert schema.DEFAULT_HEIGHT == WALL_HEIGHT


def test_boundary_walls_match_generator():
    for seed in range(5):
        level = generate_level(seed)
        h = level.arena_size / 2.0
        doc = copy.deepcopy(DOC)
        doc["bounds"].update({"min": [-h, -h], "max": [h, h]})
        walls = Scene.from_dict(doc).boundary_walls()
        got = [(w.center[0], w.center[1], w.half_extents[0], w.half_extents[1]) for w in walls]
        want = [(b.cx, b.cy, b.hx, b.hy) for b in level.walls[:4]]
        assert got == want


def test_no_walls_when_disabled():
    doc = copy.deepcopy(DOC)
    doc["bounds"]["walls"] = False
    scene = Scene.from_dict(doc)
    assert scene.boundary_walls() == ()
    assert scene.static_obstacles() == scene.obstacles


def test_behavior_keys_depend_on_type():
    ok = {"type": "constant_velocity", "speed": 1.0}
    assert schema.Behavior.from_dict(ok, "b").to_dict() == {"type": "constant_velocity", "speed": 1.0, "start_delay": 0.0}
    with pytest.raises(SceneError, match=r"b\.points: unknown key"):
        schema.Behavior.from_dict({**ok, "points": [[0, 0]]}, "b")


def test_cylinder_rejects_box_fields():
    bad = {"id": "c", "shape": "cylinder", "center": [0, 0], "radius": 0.2, "yaw": 0.0}
    with pytest.raises(SceneError, match=r"o\.yaw: unknown key"):
        schema.Obstacle.from_dict(bad, "o")
