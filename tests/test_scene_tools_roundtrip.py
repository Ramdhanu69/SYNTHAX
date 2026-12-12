"""Scene diff, ASCII preview and SVG export on every shipped scene in ``scenes/``."""

import json
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from synthax.scene.ascii_preview import render_ascii
from synthax.scene.diff import diff_scenes
from synthax.scene.io import load_scene
from synthax.scene.svg_export import SVG_NS, scene_to_svg

SCENES = sorted(
    p for p in (Path(__file__).resolve().parents[1] / "scenes").rglob("*.json")
    if json.loads(p.read_text(encoding="utf-8")).get("format") == "synthax-scene"
)
FINE = 0.05  # m per ASCII cell, small enough that no shipped object falls between cells
STEP = 0.1  # m


def shifted(point):
    return (point[0] + STEP, point[1])


def moved_copies(scene):
    """(kind, id, scene with only that object moved) for the ego and every obstacle and actor."""
    x, y, yaw = scene.ego.pose
    yield "ego", "ego", replace(scene, ego=replace(scene.ego, pose=(x + STEP, y, yaw)))
    for i, o in enumerate(scene.obstacles):
        obstacles = (*scene.obstacles[:i], replace(o, center=shifted(o.center)), *scene.obstacles[i + 1:])
        yield "obstacle", o.id, replace(scene, obstacles=obstacles)
    for i, a in enumerate(scene.actors):
        x, y, yaw = a.pose
        actors = (*scene.actors[:i], replace(a, pose=(x + STEP, y, yaw)), *scene.actors[i + 1:])
        yield "actor", a.id, replace(scene, actors=actors)


def test_there_are_shipped_scenes():
    assert {p.name for p in SCENES} >= {"corridor.json", "two_rooms.json", "level_seed_7.json"}


@pytest.mark.parametrize("path", SCENES, ids=lambda p: p.stem)
def test_diff_reports_exactly_the_moved_object(path):
    scene = load_scene(path)
    assert diff_scenes(scene, load_scene(path)).is_identical
    for kind, object_id, other in moved_copies(scene):
        diff = diff_scenes(scene, other)
        assert not diff.added and not diff.removed
        assert [(c.kind, c.id) for c in diff.changed] == [(kind, object_id)]


@pytest.mark.parametrize("path", SCENES, ids=lambda p: p.stem)
def test_the_ascii_preview_marks_every_object(path):
    scene = load_scene(path)
    text = render_ascii(scene, resolution=FINE)
    assert (text.count("E"), text.count("G"), text.count("A")) == (1, 1, len(scene.actors))
    for obstacle in scene.obstacles:  # alone on the map, each obstacle still leaves its mark
        assert "X" in render_ascii(replace(scene, obstacles=(obstacle,)), resolution=FINE), obstacle.id
    assert "X" not in render_ascii(replace(scene, obstacles=()), resolution=FINE)


@pytest.mark.parametrize("path", SCENES, ids=lambda p: p.stem)
def test_the_svg_holds_one_element_per_object(path):
    scene = load_scene(path)
    root = ET.fromstring(scene_to_svg(scene))
    assert root.tag == f"{{{SVG_NS}}}svg"
    marks = Counter((e.get("data-kind"), e.get("data-id")) for e in root.iter() if e.get("data-kind"))
    expected = Counter(
        [("bounds", None), ("goal", None), ("ego", "ego")]
        + [("obstacle", o.id) for o in scene.static_obstacles()]
        + [("actor", a.id) for a in scene.actors]
        + [("path", p.id) for p in scene.paths]
    )
    assert marks == expected
