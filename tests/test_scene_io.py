"""Scene validation rules, canonical serialization and hashing."""

import copy
import json
import math

import pytest

from synthax.scene import (
    Obstacle,
    Scene,
    SceneError,
    dump_scene,
    load_scene,
    scene_from_dict,
    scene_hash,
    scene_to_bytes,
    validate_scene,
)
from test_scene_schema import DOC


def _edit(fn):
    d = copy.deepcopy(DOC)
    fn(d)
    return d


INVALID = [
    (lambda d: d.update(format="other"), "format"),
    (lambda d: d.update(version=2), "version"),
    (lambda d: d.update(extra=1), "extra: unknown key"),
    (lambda d: d["obstacles"][1].update(foo=1), "obstacles[1].foo: unknown key"),
    (lambda d: d["bounds"].update(min=[math.nan, -5.0]), "bounds.min[0]"),
    (lambda d: d["obstacles"][0].update(half_extents=[0.5, -0.1]), "obstacles[0].half_extents[1]"),
    (lambda d: d["obstacles"][1].update(radius=-0.2), "obstacles[1].radius"),
    (lambda d: d["actors"][0].update(id="o1"), "actors[0].id: duplicate"),
    (lambda d: d["ego"].update(pose=[0.0, 1.0, 0.0]), "ego.pose: inside obstacle 'o1'"),
    (lambda d: d["ego"].update(pose=[5.1, 0.0, 0.0]), "ego.pose: outside the bounds"),
    (lambda d: d["ego"]["goal"].update(position=[2.0, 2.0]), "ego.goal.position: inside obstacle 'o2'"),
    (lambda d: d["ego"]["goal"].update(position=[9.0, 0.0]), "ego.goal.position: outside"),
    (lambda d: d["actors"][0].update(pose=[2.0, 2.1, 0.0]), "actors[0].pose: inside obstacle"),
    (lambda d: d["actors"][0]["behavior"].update(points=[[0.0, 9.0]]), "actors[0].behavior.points[0]: outside"),
    (lambda d: d["actors"][0]["behavior"].update(type="teleport"), "actors[0].behavior.type"),
    (lambda d: d["ego"]["vehicle"].update(type="boat"), "ego.vehicle.type"),
    (lambda d: d["actors"][0]["behavior"].update(speed=-1.0), "actors[0].behavior.speed"),
    (lambda d: d["actors"][0]["behavior"].update(on_finish="vanish"), "actors[0].behavior.on_finish"),
    (lambda d: d["actors"][0]["behavior"].update(follow_gap=-0.1), "actors[0].behavior.follow_gap"),
    (lambda d: d["paths"][0].update(points=[[0.0, 0.0], [0.0, 6.0]]), "paths[0].points[1]: outside"),
    (lambda d: d["bounds"].update(max=[-5.0, 5.0]), "bounds.max"),
    (lambda d: d.pop("ego"), "ego: missing key"),
    (lambda d: d["ego"].update(pose=[True, 0.0, 0.0]), "ego.pose[0]: expected a number"),
]


@pytest.mark.parametrize("edit, expected", INVALID)
def test_invalid_scene_is_rejected_with_path(edit, expected):
    with pytest.raises(SceneError) as info:
        scene_from_dict(_edit(edit))
    assert expected in str(info.value)


def test_valid_scene_passes():
    scene = scene_from_dict(DOC)
    validate_scene(scene)


def test_validate_catches_scene_built_directly():
    bad = Scene.from_dict(DOC)
    obstacle = Obstacle(id="x", shape="box", center=(0.0, -2.0), half_extents=(0.5, 0.5))
    ego_blocked = Obstacle(id="y", shape="box", center=(-4.0, 0.0), half_extents=(0.5, 0.5))
    assert validate_scene(Scene(**{**bad.__dict__, "obstacles": bad.obstacles + (obstacle,)})) is None
    with pytest.raises(SceneError, match="ego.pose: inside obstacle 'y'"):
        validate_scene(Scene(**{**bad.__dict__, "obstacles": bad.obstacles + (ego_blocked,)}))


def test_round_trip_is_lossless(tmp_path):
    scene = scene_from_dict(DOC)
    path = tmp_path / "s.json"
    dump_scene(scene, path)
    assert load_scene(path) == scene


def test_bytes_and_hash_are_canonical(tmp_path):
    scene = scene_from_dict(DOC)
    raw = scene_to_bytes(scene)
    assert raw == json.dumps(json.loads(raw), sort_keys=True, separators=(",", ":")).encode()
    # key order and integer-versus-float spelling in the source do not change the scene
    shuffled = json.dumps(dict(reversed(list(DOC.items()))))
    path = tmp_path / "s.json"
    path.write_text(shuffled)
    assert scene_hash(load_scene(path)) == scene_hash(scene)
    assert scene_hash(scene) == scene_hash(scene_from_dict(scene.to_dict()))
    assert scene_hash(scene_from_dict(_edit(lambda d: d.update(name="other")))) != scene_hash(scene)


def test_load_rejects_duplicate_keys_and_nan(tmp_path):
    path = tmp_path / "s.json"
    path.write_text('{"format": "a", "format": "synthax-scene"}')
    with pytest.raises(SceneError, match="duplicate key"):
        load_scene(path)
    path.write_text('{"format": NaN}')
    with pytest.raises(SceneError, match="not a finite number"):
        load_scene(path)
    path.write_text("{not json")
    with pytest.raises(SceneError, match="not valid JSON"):
        load_scene(path)


def test_obstacle_contains_rotated_box_and_cylinder():
    box = Obstacle(id="b", shape="box", center=(1.0, 1.0), half_extents=(1.0, 0.1), yaw=math.pi / 2)
    assert box.contains(1.0, 1.9) and not box.contains(1.5, 1.0)
    cyl = Obstacle(id="c", shape="cylinder", center=(0.0, 0.0), radius=0.5)
    assert cyl.contains(0.3, 0.3) and not cyl.contains(0.4, 0.4)
