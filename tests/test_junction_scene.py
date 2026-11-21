"""The seeded junction generator: determinism, validity, routes, mirroring, hash, traffic levels."""

import math

import numpy as np
import pytest

from synthax.scene import scene_hash, validate_scene
from synthax.scene.raster import plan_route
from synthax.scene.scenarios import JunctionConfig, generate_junction
from synthax.scene.scenarios.junction import BOT_ARMS, LEVELS

CAR_RADIUS = math.hypot(0.25, 0.12)  # circumscribed radius of the car body
DEV = range(40000, 40200)


def _route(scene):
    return next(p for p in scene.paths if p.id == "ego_route")


def _box_distance(o, x, y):
    dx = max(abs(x - o.center[0]) - o.half_extents[0], 0.0)
    dy = max(abs(y - o.center[1]) - o.half_extents[1], 0.0)
    return math.hypot(dx, dy)


def _densify(points, step=0.05):
    out = []
    for a, b in zip(points[:-1], points[1:]):
        n = max(1, math.ceil(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n) for t in range(n)]
    return out + [points[-1]]


def test_same_seed_same_scene_and_seeds_differ():
    assert generate_junction(40007, 2) == generate_junction(40007, 2)
    assert scene_hash(generate_junction(40007, 2)) == scene_hash(generate_junction(40007, 2))
    assert len({scene_hash(generate_junction(s, 2)) for s in range(40000, 40020)}) == 20


@pytest.mark.parametrize("level", sorted(LEVELS))
def test_every_generated_scene_validates(level):
    for seed in DEV:
        validate_scene(generate_junction(seed, level))


def test_a_route_exists_for_every_intent_without_traffic():
    seen = {}
    for seed in DEV:
        scene = generate_junction(seed, 0)
        seen.setdefault(scene.metadata["intent"], scene)
    assert sorted(seen) == ["left", "right", "straight"]
    for intent, scene in seen.items():
        cells = plan_route(scene, scene.ego.pose[:2], scene.ego.goal.position, inflation=CAR_RADIUS + 0.05)
        assert cells is not None, intent


def test_routes_keep_clear_of_the_buildings_and_end_at_the_goal():
    for seed in range(40000, 40050):
        scene = generate_junction(seed, 3)
        routes = [_route(scene).points] + [a.behavior.points for a in scene.actors]
        for points in routes:
            for x, y in _densify(points):
                assert min(_box_distance(o, x, y) for o in scene.obstacles) > CAR_RADIUS + 0.1
        assert _route(scene).points[-1] == scene.ego.goal.position
        assert _route(scene).points[0] == scene.ego.pose[:2]


def test_bots_keep_left_spawn_apart_and_never_use_the_ego_lane():
    for seed in range(40000, 40100):
        scene = generate_junction(seed, 3)
        poses = [a.pose for a in scene.actors]
        for x, y, yaw in poses:
            left = (-math.sin(yaw), math.cos(yaw))
            assert x * left[0] + y * left[1] == pytest.approx(0.275, abs=1e-5)  # half a lane to the left
            assert y > -0.8 or abs(x) > 0.8  # not on the south arm
        for i, a in enumerate(poses):
            for b in poses[i + 1 :]:
                assert math.dist(a[:2], b[:2]) > 0.7
        assert {m["from"] for m in scene.metadata["bots"].values()} <= set(BOT_ARMS)


def test_right_hand_traffic_is_the_mirror_image():
    def mirror(xy):
        return (-xy[0], xy[1])

    def mirror_yaw(a):
        return math.atan2(math.sin(a), -math.cos(a))

    swap = {"left": "right", "right": "left", "straight": "straight", "east": "west", "west": "east", "north": "north", "south": "south"}
    for seed in range(40000, 40030):
        left = generate_junction(seed, 2)
        right = generate_junction(seed, 2, JunctionConfig(drive_side="right"))
        validate_scene(right)
        assert right.ego.pose[:2] == pytest.approx(mirror(left.ego.pose[:2]))
        assert right.ego.pose[0] > 0.0  # keeps right, heading north
        assert right.ego.goal.position == pytest.approx(mirror(left.ego.goal.position))
        assert np.allclose(_route(right).points, [mirror(p) for p in _route(left).points])
        assert right.metadata["intent"] == swap[left.metadata["intent"]]
        for a, b in zip(left.actors, right.actors):
            assert b.pose[:2] == pytest.approx(mirror(a.pose[:2]))
            assert math.cos(b.pose[2] - mirror_yaw(a.pose[2])) == pytest.approx(1.0)
            assert np.allclose(b.behavior.points, [mirror(p) for p in a.behavior.points])
            meta_a, meta_b = left.metadata["bots"][a.id], right.metadata["bots"][b.id]
            assert {k: swap[v] for k, v in meta_a.items()} == meta_b
        assert sorted(mirror(o.center) for o in left.obstacles) == sorted(o.center for o in right.obstacles)


def test_scene_hash_is_stable():
    # Coordinates are rounded to 6 decimals, so the hash does not depend on the platform's last bit.
    assert scene_hash(generate_junction(40000, 2)) == GOLDEN_40000_LEVEL_2


def test_levels_increase_the_bot_count_as_specified():
    for level, (lo, hi, *_rest) in LEVELS.items():
        counts = [len(generate_junction(seed, level).actors) for seed in DEV]
        assert min(counts) == lo and max(counts) == hi
    fast = generate_junction(40000, 3).actors
    assert all(a.behavior.speed > 0.5 * 1.3 - 1e-9 for a in fast)
    assert all(a.behavior.on_finish == "despawn" for a in fast)


def test_intent_depends_on_the_seed_only():
    for seed in range(40000, 40020):
        assert len({generate_junction(seed, level).metadata["intent"] for level in LEVELS}) == 1


def test_bad_arguments_are_rejected():
    with pytest.raises(ValueError, match="traffic_level"):
        generate_junction(40000, 4)
    with pytest.raises(ValueError, match="drive_side"):
        JunctionConfig(drive_side="middle")


GOLDEN_40000_LEVEL_2 = "6e7d2a87971b07e6b99528cd5529913fd7ac2a5ceb86594d338e9081b3d917d4"
