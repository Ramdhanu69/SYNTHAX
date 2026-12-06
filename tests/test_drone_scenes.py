"""Drone scenes: determinism, the free corridor, validation and size caps."""

import dataclasses

import pytest

from synthax.drone.scenes import (
    CORRIDOR,
    MAX_BOXES,
    MAX_SIZE,
    DroneSceneError,
    make_scene,
    obstacle_field,
    occupancy,
    reachable,
    scene_hash,
    to_dict,
    tunnel,
    validate,
)
from synthax.drone.world import RADIUS, Box3

NAMES = ("field_easy", "field_dense", "tunnel")


@pytest.mark.parametrize("name", NAMES)
def test_same_seed_same_scene_and_hash(name):
    a, b = make_scene(name, 7), make_scene(name, 7)
    assert a == b and scene_hash(a) == scene_hash(b) and len(scene_hash(a)) == 64
    assert scene_hash(make_scene(name, 8)) != scene_hash(a)


@pytest.mark.parametrize("name", NAMES)
def test_every_scene_is_valid_capped_and_reachable(name):
    for seed in range(30):
        scene = make_scene(name, seed)
        assert validate(scene) is scene
        assert len(scene.boxes) <= MAX_BOXES and all(s <= m for s, m in zip(scene.size, MAX_SIZE))
        assert reachable(scene, RADIUS + 0.1), (name, seed)


def test_obstacle_fields_leave_a_corridor_wider_than_one_metre():
    for seed in range(30):
        scene = obstacle_field(seed, 1.0)
        assert reachable(scene, CORRIDOR / 2.0)
        assert scene.start[0] < 2.0 and scene.goal[0] > scene.size[0] - 2.0  # opposite ends
        assert {b.kind for b in scene.boxes} <= {"pillar", "wall"}
        assert len({b.z1 for b in scene.boxes}) > 1  # varied heights


def test_density_adds_boxes():
    easy = sum(len(obstacle_field(s, 0.0).boxes) for s in range(10))
    dense = sum(len(obstacle_field(s, 1.0).boxes) for s in range(10))
    assert dense > 2 * easy
    with pytest.raises(DroneSceneError):
        obstacle_field(0, 1.5)


def test_tunnels_have_walls_and_narrow_passages():
    bent = 0
    for seed in range(20):
        scene = tunnel(seed)
        kinds = {b.kind for b in scene.boxes}
        assert "tunnel" in kinds and kinds & {"ring", "block"}
        walls = sorted({b.center[1] for b in scene.boxes if b.id.endswith("l")})
        bent += len(walls) > 1
        assert not reachable(scene, 0.8)  # the passages are narrower than 1.6 m
    assert 0 < bent < 20  # some straight, some bending


def test_grid_marks_boxes_and_the_arena_shell():
    scene = make_scene("field_easy", 0)
    occ = occupancy(scene, 0.0)
    assert occ.shape == (64, 32, 12) and not occ[:, :, 4:].all()
    assert occupancy(scene, 0.3)[0].all() and occupancy(scene, 0.3)[:, :, 0].all()


def test_validation_rejects_broken_scenes():
    scene = make_scene("field_easy", 0)
    bad = [
        dataclasses.replace(scene, size=(100.0, 8.0, 3.0)),
        dataclasses.replace(scene, goal=(float("nan"), 1.0, 1.0)),
        dataclasses.replace(scene, boxes=scene.boxes + (Box3("x", "pillar", (15.0, scene.goal[1]), (0.5, 0.5), 0.0, 3.0),)),
        dataclasses.replace(scene, boxes=tuple(Box3(f"b{i}", "pillar", (8.0, 4.0), (0.1, 0.1), 0, 1) for i in range(MAX_BOXES + 1))),
        dataclasses.replace(scene, boxes=(Box3("a", "pillar", (8.0, 4.0), (0.1, 0.1), 0, 9.0),)),
        dataclasses.replace(scene, boxes=(Box3("a", "cloud", (8.0, 4.0), (0.1, 0.1), 0, 1.0),)),
    ]
    for s in bad:
        with pytest.raises(DroneSceneError):
            validate(s)
    with pytest.raises(DroneSceneError):
        make_scene("moon", 0)


def test_plain_form_is_json_ready():
    d = to_dict(make_scene("tunnel", 2))
    assert set(d) == {"kind", "seed", "size", "start", "goal", "goal_radius", "boxes"}
    assert set(d["boxes"][0]) == {"id", "kind", "center", "half", "z0", "z1"}
