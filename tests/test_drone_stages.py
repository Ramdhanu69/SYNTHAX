"""DroneGoalSource: stage scenes build, validate, repeat by seed, keep the free corridor and match the shipped scenes."""

import pytest

from synthax.drone.env import DroneEnv
from synthax.drone.scenes import CORRIDOR, DroneSceneError, make_scene, reachable, scene_hash, validate
from synthax.drone.stages import DroneGoalSource, check_stage


def stage(name, **kw):
    base = {"name": name, "kind": "field", "density": 0.35, "goal_distance": None, "obstacle_fraction": 1.0,
            "jitter": False}
    return {**base, **kw}


STAGES = [
    stage("a", goal_distance=2.0, obstacle_fraction=0.0),
    stage("b", obstacle_fraction=0.0),
    stage("c", obstacle_fraction=0.0, jitter=True),
    stage("d1", obstacle_fraction=1 / 3),
    stage("d2", obstacle_fraction=2 / 3),
    stage("d3"),
    stage("e", density=0.8),
    stage("f", kind="tunnel", density=None),
]
SEEDS = range(12)


@pytest.mark.parametrize("st", STAGES, ids=lambda s: s["name"])
def test_each_stage_builds_validates_repeats_and_keeps_the_corridor(st):
    source = DroneGoalSource(st)
    for seed in SEEDS:
        scene = source.scene(seed)
        assert validate(scene) is scene
        assert scene == DroneGoalSource(st).scene(seed) and scene_hash(scene) == scene_hash(source.scene(seed))
        if st["kind"] == "field":
            assert reachable(scene, CORRIDOR / 2.0), (st["name"], seed)


def test_empty_and_partial_stages():
    for seed in SEEDS:
        full = make_scene("field_easy", seed)
        a, b = DroneGoalSource(STAGES[0]).scene(seed), DroneGoalSource(STAGES[1]).scene(seed)
        assert a.boxes == () == b.boxes and b.goal == full.goal and b.start == full.start
        assert abs(((a.goal[0] - a.start[0]) ** 2 + (a.goal[1] - a.start[1]) ** 2) ** 0.5 - 2.0) < 1e-9
        assert a.goal[2] == full.goal[2]
        third, two = DroneGoalSource(STAGES[3]).scene(seed), DroneGoalSource(STAGES[4]).scene(seed)
        assert len(third.boxes) == round(len(full.boxes) / 3) and len(two.boxes) == round(len(full.boxes) * 2 / 3)
        assert set(third.boxes) <= set(full.boxes) and set(two.boxes) <= set(full.boxes)


def test_jitter_moves_the_goal_in_height_and_sideways():
    goals = [DroneGoalSource(STAGES[2]).scene(seed).goal for seed in SEEDS]
    assert len({round(g[2], 3) for g in goals}) == len(goals) and min(g[2] for g in goals) >= 0.5
    assert all(g[0] == make_scene("field_easy", 0).goal[0] for g in goals)


def test_full_stages_are_the_shipped_scenes():
    for seed in SEEDS:
        assert scene_hash(DroneGoalSource(STAGES[5]).scene(seed)) == scene_hash(make_scene("field_easy", seed))
        assert scene_hash(DroneGoalSource(STAGES[6]).scene(seed)) == scene_hash(make_scene("field_dense", seed))
        assert scene_hash(DroneGoalSource(STAGES[7]).scene(seed)) == scene_hash(make_scene("tunnel", seed))
    assert scene_hash(DroneGoalSource().scene(3)) == scene_hash(make_scene("field_easy", 3))


def test_bad_stages_are_refused():
    bad = [
        {"name": "a"},
        stage("x", kind="cave"),
        stage("x", density=1.5),
        stage("x", kind="tunnel"),  # a tunnel has no density
        stage("x", goal_distance=-1.0),
        stage("x", obstacle_fraction=2.0),
        stage("x", jitter="yes"),
        stage(""),
        "a",
    ]
    for s in bad:
        with pytest.raises(DroneSceneError):
            check_stage(s)


def test_the_env_flies_a_stage_source():
    env = DroneEnv(DroneGoalSource(STAGES[0]))
    obs, info = env.reset(seed=0, options={"level_seed": 5})
    assert env.scene == DroneGoalSource(STAGES[0]).scene(5) and env.observation_space.contains(obs)
    assert info["max_steps"] < 500  # about 2 m to go
    env.close()
