"""``synthax.scene.custom``: editor documents to scenes, and every validation rule."""

import copy
import math

import pytest

from synthax.scene import scene_hash, validate_scene
from synthax.scene.custom import MAX_BOTS, MAX_OBSTACLES, MAX_ROUTE, CustomError, build_scene, check_document

DOC = {
    "name": "test",
    "size": [10, 6],
    "obstacles": [
        {"kind": "box", "x": 5, "y": 1.5, "w": 1, "h": 1, "yaw": 0},
        {"kind": "cone", "x": 3, "y": 4.5, "w": 0.2, "h": 0.2, "yaw": 0},
        {"kind": "wall", "x": 7, "y": 5, "w": 0.2, "h": 1.6, "yaw": 0.3},
    ],
    "start": [1, 3, 0],
    "goal": [9, 3],
    "route": [[5, 3.2]],
    "bots": [{"start": [2, 1, 0], "route": [[8, 1]]}],
}


def with_(**changes):
    doc = copy.deepcopy(DOC)
    doc.update(changes)
    return doc


def wheres(doc):
    return [(e["where"], e["message"]) for e in check_document(doc)]


def test_valid_document_builds_a_valid_scene_with_a_stable_hash():
    assert check_document(DOC) == []
    scene = build_scene(DOC)
    validate_scene(scene)
    assert scene_hash(scene) == scene_hash(build_scene(copy.deepcopy(DOC)))
    assert scene.name == "custom: test"
    assert scene.bounds.min == (0.0, 0.0) and scene.bounds.max == (10.0, 6.0)
    assert [o.tag for o in scene.obstacles] == ["box", "cone", "wall"]
    assert scene.obstacles[2].yaw == 0.3 and scene.obstacles[0].half_extents == (0.5, 0.5)
    assert scene.ego.vehicle.type == "car" and scene.ego.pose == (1.0, 3.0, 0.0)
    route = next(p for p in scene.paths if p.id == "ego_route")
    assert route.points == ((1.0, 3.0), (5.0, 3.2), (9.0, 3.0))
    (bot,) = scene.actors
    assert bot.vehicle.type == "car" and bot.behavior.type == "waypoints"
    assert bot.behavior.points == ((2.0, 1.0), (8.0, 1.0))


def test_minimal_document():
    scene = build_scene({"size": [4, 4], "start": [0.5, 0.5, 0], "goal": [3.5, 3.5]})
    assert scene.name == "custom" and scene.obstacles == () and scene.actors == ()


@pytest.mark.parametrize(
    "doc, where, message",
    [
        ([], "document", "expected an object"),
        ({"size": [5, 5], "start": [1, 1, 0]}, "goal", "missing"),
        (with_(extra=1), "extra", "unknown key"),
        (with_(size=[2, 6]), "size[0]", "between"),
        (with_(size=[10, 31]), "size[1]", "between"),
        (with_(size=[10, True]), "size[1]", "finite number"),
        (with_(start=[1, math.nan, 0]), "start[1]", "finite number"),
        (with_(start=[1, 3]), "start", "3 numbers"),
        (with_(name="x" * 65), "name", "at most 64"),
        (with_(obstacles=[{"kind": "tree", "x": 5, "y": 1, "w": 1, "h": 1, "yaw": 0}]), "obstacles[0].kind", "one of"),
        (with_(obstacles=[{"kind": "box", "x": 5, "y": 1, "w": 1, "h": 1}]), "obstacles[0].yaw", "missing"),
        (with_(obstacles=[{"kind": "box", "x": 5, "y": 1, "w": 0, "h": 1, "yaw": 0}]), "obstacles[0].w", "between"),
        (with_(obstacles=[{"kind": "box", "x": 5, "y": 1, "w": 1, "h": 1, "yaw": 0, "z": 1}]), "obstacles[0].z", "unknown"),
        (with_(obstacles={"a": 1}), "obstacles", "expected a list"),
        (with_(route=[[1, 1]] * (MAX_ROUTE + 1)), "route", "too many points"),
        (with_(bots=[{"start": [2, 1, 0], "route": []}]), "bots[0].route", "at least one"),
        (with_(bots=[{"start": [2, 1, 0]}]), "bots[0].route", "missing"),
    ],
)
def test_shape_errors(doc, where, message):
    found = wheres(doc)
    assert any(w == where and message in m for w, m in found), found


def test_too_many_objects():
    many = [{"kind": "cone", "x": 0.5, "y": 0.5, "w": 0.1, "h": 0.1, "yaw": 0}] * (MAX_OBSTACLES + 1)
    assert ("obstacles", f"too many objects: {MAX_OBSTACLES + 1}, at most {MAX_OBSTACLES}") in wheres(with_(obstacles=many))
    bots = [{"start": [2, 1, 0], "route": [[8, 1]]}] * (MAX_BOTS + 1)
    assert any(w == "bots" and "too many bots" in m for w, m in wheres(with_(bots=bots)))


@pytest.mark.parametrize(
    "doc, where",
    [
        (with_(start=[11, 3, 0]), "start"),
        (with_(goal=[9, -0.1]), "goal"),
        (with_(route=[[5, 7]]), "route[0]"),
        (with_(bots=[{"start": [2, 1, 0], "route": [[12, 1]]}]), "bots[0].route[0]"),
        (with_(obstacles=[{"kind": "wall", "x": 9.8, "y": 3, "w": 1, "h": 0.2, "yaw": 0}]), "obstacles[0]"),
    ],
)
def test_outside_the_map(doc, where):
    assert (where, "outside the map") in wheres(doc)


def test_overlaps():
    on_start = with_(obstacles=[{"kind": "box", "x": 1.2, "y": 3, "w": 0.2, "h": 0.2, "yaw": 0}])
    assert ("start", "the car overlaps obstacles[0]") in wheres(on_start)
    on_goal = with_(obstacles=[{"kind": "box", "x": 9, "y": 3, "w": 0.5, "h": 0.5, "yaw": 0}])
    assert ("goal", "inside obstacles[0]") in wheres(on_goal)
    on_route = with_(route=[[5, 1.5]])
    assert ("route[0]", "inside obstacles[0]") in wheres(on_route)
    bot_route = with_(bots=[{"start": [2, 1, 0], "route": [[5, 1.2]]}])
    assert ("bots[0].route[0]", "inside obstacles[0]") in wheres(bot_route)
    bot_on_start = with_(bots=[{"start": [1.3, 3, 0], "route": [[8, 1]]}])
    assert ("bots[0].start", "overlapping the car at start") in wheres(bot_on_start)
    two_bots = with_(bots=[{"start": [2, 1, 0], "route": [[8, 1]]}, {"start": [2.2, 1, 0], "route": [[8, 1]]}])
    assert ("bots[1].start", "overlapping the car at bots[0].start") in wheres(two_bots)


def test_unreachable_goal():
    wall = {"kind": "wall", "x": 6, "y": 3, "w": 0.3, "h": 6, "yaw": 0}
    doc = with_(obstacles=[wall], route=[], bots=[])
    assert [w for w, _ in wheres(doc)] == ["goal"] and "unreachable" in check_document(doc)[0]["message"]
    with pytest.raises(CustomError) as e:
        build_scene(doc)
    assert e.value.errors == check_document(doc)
    gap = [dict(wall, y=1.2, h=2.4), dict(wall, y=4.8, h=2.4)]  # a 1.2 m gap in the middle
    assert check_document(with_(obstacles=gap, route=[], bots=[])) == []


def test_reachability_needs_no_route():
    no_route = {k: v for k, v in DOC.items() if k != "route"}
    assert check_document(no_route) == []
    route = next(p for p in build_scene(no_route).paths if p.id == "ego_route")
    assert route.points == ((1.0, 3.0), (9.0, 3.0))
    # Recorded when the route became optional for the goal-only learner: documents with routes hash the same.
    assert scene_hash(build_scene(DOC)) == "abfc7055e13e52169a9a3ab54de291c173a1368678d805301d498919402bcc64"


def test_goal_sealed_off_by_walls_is_unreachable():
    box = [  # a closed square of walls around the goal at (8, 3)
        {"kind": "wall", "x": 8, "y": 4, "w": 2.3, "h": 0.3, "yaw": 0},
        {"kind": "wall", "x": 8, "y": 2, "w": 2.3, "h": 0.3, "yaw": 0},
        {"kind": "wall", "x": 7, "y": 3, "w": 0.3, "h": 2.3, "yaw": 0},
        {"kind": "wall", "x": 9, "y": 3, "w": 0.3, "h": 2.3, "yaw": 0},
    ]
    doc = with_(obstacles=box, goal=[8, 3], route=[], bots=[])
    assert [(e["where"], "unreachable" in e["message"]) for e in check_document(doc)] == [("goal", True)]


def test_gap_narrower_than_the_car_is_unreachable():
    wall = {"kind": "wall", "x": 6, "y": 3, "w": 0.3, "h": 6, "yaw": 0}
    car_width = 0.24  # m: 2 x the car's 0.12 m half width
    for gap, reachable in ((0.2, False), (car_width, False), (0.6, True)):
        half = (6 - gap) / 4  # two walls of (6 - gap) / 2 m, one from each side of the map
        walls = [dict(wall, y=half, h=2 * half), dict(wall, y=6 - half, h=2 * half)]
        errors = check_document(with_(obstacles=walls, route=[], bots=[]))
        assert (errors == []) is reachable, gap
        if not reachable:
            assert [e["where"] for e in errors] == ["goal"]
