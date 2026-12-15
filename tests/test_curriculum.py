"""``synthax.train.curriculum``: promotion, no demotion, serialisation, and stage d is the real map."""

import sys

import pytest

from synthax.scene import scene_hash
from synthax.sim.goal_env import CustomSource, GoalEnv, JunctionGoalSource
from synthax.train.curriculum import CLOSE_GOAL, STAGES, Curriculum
from test_goal_env import NARROW_GAP


def test_stages():
    assert [s["name"] for s in STAGES["custom"]] == ["a", "b", "c1", "c2", "c3", "d"]
    assert [s["obstacles"] for s in STAGES["custom"]] == [0.0, 0.0, 1 / 3, 2 / 3, 1.0, 1.0]
    assert STAGES["custom"][0]["goal_distance"] == CLOSE_GOAL
    assert [s["traffic_level"] for s in STAGES["junction"]] == [0, 1, 2, 3]
    assert [s["name"] for s in STAGES["drone"]] == ["a", "b", "c", "d1", "d2", "d3", "e", "f"]
    assert [s["obstacle_fraction"] for s in STAGES["drone"]] == [0.0, 0.0, 0.0, 1 / 3, 2 / 3, 1.0, 1.0, 1.0]
    assert STAGES["drone"][0]["goal_distance"] == CLOSE_GOAL and STAGES["drone"][-1]["kind"] == "tunnel"
    with pytest.raises(ValueError):
        Curriculum("boat")


def test_promotes_on_the_rolling_rate_with_a_full_window():
    c = Curriculum("custom", window=10, threshold=0.7)
    assert c.stage["name"] == "a" and c.success_rate() is None
    assert not any(c.record(True) for _ in range(9))  # the window is not full yet
    assert c.record(True) and c.stage["name"] == "b" and c.results == []
    for _ in range(10):
        c.record(False)
    assert c.stage["name"] == "b"
    outcomes = [True] * 6 + [False] * 3 + [True]  # at most 6 of 10 holds; 7 of the last 10 promotes
    assert [c.record(o) for o in outcomes] == [False] * 9 + [True] and c.stage["name"] == "c1"
    assert c.promotions == [{"stage": "b", "episode": 10}, {"stage": "c1", "episode": 30}]


def test_never_goes_back_and_stops_at_the_last_stage():
    c = Curriculum("junction", window=5, threshold=0.6)
    names = []
    for _ in range(5):
        for success in [True] * 5 + [False] * 20:  # each stage is passed, then failed for a long time
            c.record(success)
            names.append(c.stage["name"])
    order = [n for i, n in enumerate(names) if i == 0 or names[i - 1] != n]
    assert order == ["a", "b", "c", "d"] and c.final
    assert not c.record(True) and c.stage == {"name": "d", "traffic_level": 3}


def test_deterministic_and_serialisable(tmp_path):
    outcomes = [i % 5 != 0 for i in range(500)]  # 80% success
    a, b = Curriculum("custom", window=20), Curriculum("custom", window=20)
    for i, o in enumerate(outcomes):
        a.record(o)
        b.record(o)
        if i == 250:
            a.save(tmp_path / "curriculum.json")
            c = Curriculum.load(tmp_path / "curriculum.json")
            assert c.state() == a.state()
    assert a.state() == b.state()
    for o in outcomes[251:]:
        c.record(o)
    assert c.state() == a.state() and a.final and len(a.promotions) == 5
    with pytest.raises(ValueError):
        Curriculum.from_state({**a.state(), "index": 6})


def test_stage_d_is_the_real_map_and_reaches_the_environment():
    stages = {s["name"]: s for s in STAGES["custom"]}
    exact = CustomSource(NARROW_GAP, 0.0)
    exact.stage = stages["d"]
    assert all(scene_hash(exact.scene(seed)) == exact.map_hash for seed in range(5))
    exact.stage = stages["c3"]
    assert scene_hash(exact.scene(0)) == exact.map_hash  # all obstacles, no jitter

    c = Curriculum("custom")
    env = GoalEnv(CustomSource(NARROW_GAP, 0.1))
    _, info = env.reset(seed=0, options=c.reset_options())
    assert info["stage"] == "a" and env.scene.obstacles == ()
    c.index = len(c.stages) - 1
    _, info = env.reset(seed=0, options=c.reset_options())
    assert info["stage"] == "d" and len(env.scene.obstacles) == 4 and scene_hash(env.scene) != exact.map_hash

    junction = GoalEnv(JunctionGoalSource(), tracks=True)
    _, info = junction.reset(seed=0, options=Curriculum("junction").reset_options())
    assert info["stage"] == "a" and junction.scene.metadata["traffic_level"] == 0


def test_drone_promotes_never_goes_back_and_round_trips(tmp_path):
    c = Curriculum("drone", window=10, threshold=0.7)
    names = []
    for _ in range(9):
        for success in [True] * 10 + [False] * 30:  # pass each stage, then fail for a long time
            c.record(success)
            names.append(c.stage["name"])
    order = [n for i, n in enumerate(names) if i == 0 or names[i - 1] != n]
    assert order == ["a", "b", "c", "d1", "d2", "d3", "e", "f"] and c.final
    c.save(tmp_path / "drone.json")
    assert Curriculum.load(tmp_path / "drone.json").state() == c.state()
    assert c.promotions[0] == {"stage": "b", "episode": 10}


def test_drone_stage_options_reach_the_environment_and_bad_names_are_refused():
    from synthax.drone.env import DroneEnv
    from synthax.drone.scenes import DroneSceneError, make_scene
    from synthax.drone.stages import DroneGoalSource

    c = Curriculum("drone")
    env = DroneEnv(DroneGoalSource())
    _, info = env.reset(seed=0, options={**c.reset_options(), "level_seed": 3})
    assert info["stage"] == "a" and env.scene.boxes == ()
    c.index = 5  # d3
    _, info = env.reset(seed=0, options={**c.reset_options(), "level_seed": 3})
    assert info["stage"] == "d3" and env.scene == make_scene("field_easy", 3)
    _, info = env.reset(options={"level_seed": 3})  # the stage stays until changed
    assert info["stage"] == "d3"
    with pytest.raises(DroneSceneError):
        env.reset(options={"stage": {**c.stage, "name": "z9"}})
    with pytest.raises(ValueError):
        DroneEnv("field_easy").reset(options={"stage": c.stage})  # a named scene has no stages
    env.close()


def test_pure_python():
    source = open(sys.modules[Curriculum.__module__].__file__, encoding="utf-8").read()
    assert "import torch" not in source and "numpy" not in source
