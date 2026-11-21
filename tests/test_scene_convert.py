"""Level <-> scene conversion."""

import copy

import pytest

from synthax.engine import generate_level
from synthax.scene import SceneError, scene_from_dict, scene_hash
from synthax.scene.convert import level_to_scene, scene_to_level
from test_scene_schema import DOC


@pytest.mark.parametrize("seed", range(100))
def test_level_round_trip(seed):
    level = generate_level(seed)
    scene = level_to_scene(level)
    assert scene_to_level(scene) == level
    # through the dict (and so JSON) form as well
    assert scene_to_level(scene_from_dict(scene.to_dict())) == level


def test_obstacles_keep_generator_order():
    level = generate_level(3)
    scene = level_to_scene(level)
    assert [(o.center, o.half_extents) for o in scene.obstacles] == [
        ((b.cx, b.cy), (b.hx, b.hy)) for b in level.walls[4:]
    ]
    assert [(w.center, w.half_extents) for w in scene.boundary_walls()] == [
        ((b.cx, b.cy), (b.hx, b.hy)) for b in level.walls[:4]
    ]
    assert level_to_scene(level).metadata == {"level_seed": 3}
    assert scene_hash(level_to_scene(generate_level(3))) == scene_hash(scene)


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda d: d["bounds"].update(walls=False), "bounds.walls"),
        (lambda d: d["bounds"].update(min=[-5.0, -4.0], max=[5.0, 4.0]), "square"),
        (lambda d: d["bounds"].update(min=[-4.0, -4.0], max=[5.0, 5.0]), "square"),
        (lambda d: d["ego"]["vehicle"].update(type="car"), "diffdrive"),
        (lambda d: None, r"obstacles\[0\]"),  # DOC has a rotated box
    ],
)
def test_scene_to_level_rejects_other_scenes(edit, message):
    d = copy.deepcopy(DOC)
    edit(d)
    with pytest.raises(SceneError, match=message):
        scene_to_level(scene_from_dict(d))
