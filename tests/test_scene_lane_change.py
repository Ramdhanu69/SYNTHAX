from synthax.scene import scene_hash, validate_scene
from synthax.scene.scenarios.lane_change import LaneChangeConfig, generate_lane_change


def test_lane_change_determinism():
    a = generate_lane_change(seed=11)
    b = generate_lane_change(seed=11)
    c = generate_lane_change(seed=12)

    assert scene_hash(a) == scene_hash(b)
    assert scene_hash(a) != scene_hash(c)


def test_lane_change_validity_and_free_adjacent_lane():
    for seed in (0, 3, 9, 25):
        scene = generate_lane_change(seed=seed, config=LaneChangeConfig(num_slow_cars=3))
        validate_scene(scene)
        assert len(scene.actors) == 3

        free_y = scene.metadata["free_lane_y"]
        ego_x, ego_y, _ = scene.ego.pose
        for actor in scene.actors:
            ax, ay, _ = actor.pose
            assert ax > ego_x
            assert abs(ay - ego_y) < 0.2
            assert abs(ay - free_y) >= 0.8
            assert actor.behavior.type == "waypoints"
            assert actor.behavior.speed > 0.0
            assert actor.behavior.points[-1][1] == ego_y
