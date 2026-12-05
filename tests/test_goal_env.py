"""``synthax.sim.goal_env``: the goal-only car environment and its scene sources."""

import copy
import math
from dataclasses import replace

import gymnasium as gym
import numpy as np
import pytest

import synthax.sim  # noqa: F401  (registers Synthax-Goal-v0)
from synthax.scene import scene_hash, validate_scene
from synthax.scene.custom import CAR_CLEARANCE
from synthax.scene.raster import plan_route
from synthax.scene.scenarios.parking_lot import generate_parking_lot
from synthax.sim.goal_env import CustomSource, GoalEnv, JunctionGoalSource

NARROW_GAP = {  # the editor's "Narrow gap" example (static/js/presets.js)
    "name": "Narrow gap",
    "size": [12, 8],
    "obstacles": [
        {"kind": "wall", "x": 6, "y": 1.85, "w": 0.3, "h": 3.7, "yaw": 0},
        {"kind": "wall", "x": 6, "y": 6.15, "w": 0.3, "h": 3.7, "yaw": 0},
        {"kind": "box", "x": 3, "y": 1, "w": 1, "h": 1, "yaw": 0},
        {"kind": "box", "x": 9.5, "y": 2, "w": 1.5, "h": 1.5, "yaw": 0},
    ],
    "start": [1, 2.5, 0],
    "goal": [11, 6],
    "route": [[3, 4], [8, 4]],
    "bots": [],
}
BOT = {"start": [2, 7, 0], "route": [[10, 7]]}


def with_(**changes):
    doc = copy.deepcopy(NARROW_GAP)
    doc.update(changes)
    return doc


def rollout(env, seed, steps=60, actions_seed=1):
    rng = np.random.default_rng(actions_seed)
    obs, _ = env.reset(seed=seed, options={"level_seed": seed})
    out, rewards = [obs], []
    for _ in range(steps):
        obs, reward, terminated, truncated, _ = env.step(rng.uniform(-1, 1, 2).astype(np.float32))
        out.append(obs)
        rewards.append(reward)
        if terminated or truncated:
            break
    return np.array(out), rewards


def test_observation_ignores_the_route():
    runs = [rollout(GoalEnv(CustomSource(doc)), seed=3) for doc in (
        NARROW_GAP, with_(route=[[2, 6], [9, 7]]), {k: v for k, v in NARROW_GAP.items() if k != "route"},
    )]
    for obs, rewards in runs[1:]:
        np.testing.assert_array_equal(obs, runs[0][0])
        assert rewards == runs[0][1]
    scene = CustomSource(NARROW_GAP).base
    no_paths = rollout(GoalEnv(replace(scene, paths=())), seed=3)
    np.testing.assert_array_equal(no_paths[0], runs[0][0])


def test_bounded_and_deterministic_per_seed():
    a, b = GoalEnv(CustomSource(NARROW_GAP, 0.1)), GoalEnv(CustomSource(NARROW_GAP, 0.1))
    assert a.observation_space.shape == (24,) and not a.tracks
    obs_a, _ = rollout(a, seed=5, steps=200)
    obs_b, _ = rollout(b, seed=5, steps=200)
    np.testing.assert_array_equal(obs_a, obs_b)
    assert np.all(np.abs(obs_a) <= 1.0) and obs_a.dtype == np.float32
    assert all(a.observation_space.contains(o) for o in obs_a)
    obs_c, _ = rollout(a, seed=6, steps=200)
    assert not np.array_equal(obs_a[0], obs_c[0])


@pytest.mark.parametrize("make", [
    lambda: GoalEnv(CustomSource(with_(bots=[BOT]))),
    lambda: GoalEnv(JunctionGoalSource(), tracks=True),
    lambda: GoalEnv(generate_parking_lot(0)),
    lambda: gym.make("Synthax-Goal-v0", scene_source=CustomSource(NARROW_GAP)),
])
def test_runs_on_custom_maps_the_junction_and_the_parking_lot(make):
    env = make()
    base = env.unwrapped
    assert base.observation_space.shape == ((36,) if base.tracks else (24,))
    obs, info = env.reset(seed=0)
    assert env.observation_space.contains(obs) and info["max_steps"] > 0
    for _ in range(30):
        obs, _, terminated, truncated, info = env.step(env.action_space.sample())
        assert env.observation_space.contains(obs)
        if terminated or truncated:
            break
    env.close()


def test_tracks_default_follows_the_scene():
    assert GoalEnv(CustomSource(with_(bots=[BOT]))).tracks
    assert GoalEnv(generate_parking_lot(0)).tracks
    assert not GoalEnv(CustomSource(NARROW_GAP)).tracks


def test_the_boundary_ends_the_episode():
    env = GoalEnv(CustomSource({"size": [4, 4], "start": [1, 2, math.pi], "goal": [3, 2]}))
    env.reset(seed=0)
    for _ in range(300):
        _, reward, terminated, truncated, info = env.step(np.array([0.0, 1.0], dtype=np.float32))
        if terminated or truncated:
            break
    assert terminated and info["collided_with"] == "wall" and reward < -9


def test_timeout_scales_with_the_goal_distance():
    near = GoalEnv(CustomSource({"size": [12, 4], "start": [1, 2, 0], "goal": [3, 2]}))
    far = GoalEnv(CustomSource({"size": [12, 4], "start": [1, 2, 0], "goal": [11, 2]}))
    n, f = near.reset(seed=0)[1]["max_steps"], far.reset(seed=0)[1]["max_steps"]
    assert n == math.ceil((10 + 3 * 2) * 30) and f == math.ceil((10 + 3 * 10) * 30)
    near.reset(seed=0)
    for step in range(n):
        _, _, terminated, truncated, info = near.step(np.zeros(2, dtype=np.float32))
        assert not terminated
    assert truncated and info["episode_steps"] == n


def test_stage_comes_through_the_reset_options_and_stays():
    env = GoalEnv(CustomSource(NARROW_GAP))
    close = {"name": "a", "goal_distance": 2.0, "obstacles": 0.0, "jitter": False}
    _, info = env.reset(seed=0, options={"stage": close})
    assert info["stage"] == "a" and env.scene.obstacles == ()
    assert math.dist(env.scene.ego.pose[:2], env.scene.ego.goal.position) == pytest.approx(2.0)
    assert env.reset(seed=1)[1]["stage"] == "a"
    _, info = env.reset(seed=2, options={"stage": None})
    assert info["stage"] is None and scene_hash(env.scene) == env.source.map_hash
    with pytest.raises(ValueError, match="no curriculum stages"):
        GoalEnv(generate_parking_lot(0)).reset(seed=0, options={"stage": close})


def test_junction_stage_sets_the_traffic_level():
    source = JunctionGoalSource()
    source.stage = {"name": "c", "traffic_level": 2}
    assert all(source.scene(seed).metadata["traffic_level"] == 2 for seed in range(4))
    source.stage = None
    assert [source.scene(seed).metadata["traffic_level"] for seed in range(4)] == [0, 1, 2, 3]


def test_custom_source_jitter_zero_is_the_exact_map_and_keeps_its_hash():
    source = CustomSource(NARROW_GAP, 0.0)
    assert all(source.scene(seed) is source.base for seed in range(5))
    jittered = CustomSource(NARROW_GAP, 0.1)
    assert jittered.map_hash == source.map_hash
    hashes = [scene_hash(jittered.scene(seed)) for seed in range(5)]
    assert hashes == [scene_hash(jittered.scene(seed)) for seed in range(5)]
    assert len(set(hashes)) == 5 and source.map_hash not in hashes


@pytest.mark.parametrize("jitter", [0.1, 0.6])
def test_custom_source_jitter_never_gives_an_invalid_scene(jitter):
    source = CustomSource(NARROW_GAP, jitter)
    for seed in range(25):
        scene = source.scene(seed)
        validate_scene(scene)
        assert plan_route(scene, scene.ego.pose[:2], scene.ego.goal.position, inflation=CAR_CLEARANCE) is not None
        (sx, sy, _), (bx, by, _) = scene.ego.pose, source.base.ego.pose
        assert abs(sx - bx) <= jitter and abs(sy - by) <= jitter


def test_custom_source_stage_keeps_a_seeded_fraction_of_obstacles():
    source = CustomSource(NARROW_GAP, 0.1)
    source.stage = {"name": "c1", "goal_distance": None, "obstacles": 1 / 3, "jitter": False}
    kept = [tuple(o.center for o in source.scene(seed).obstacles) for seed in range(8)]
    assert all(len(k) == 1 for k in kept) and len(set(kept)) > 1
    assert kept == [tuple(o.center for o in source.scene(seed).obstacles) for seed in range(8)]


def test_custom_source_rejects_an_invalid_document():
    with pytest.raises(ValueError):
        CustomSource(with_(goal=[6, 1]))
    with pytest.raises(ValueError):
        CustomSource(NARROW_GAP, -0.1)
