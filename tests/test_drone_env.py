"""DroneEnv: spaces and bounds, determinism, goal-only observation, rewards and a 300-step run."""

import dataclasses
import pathlib

import gymnasium as gym
import numpy as np

import synthax.sim  # noqa: F401  registers Synthax-Drone-v0
from synthax.drone import env as env_module
from synthax.drone.autopilot import Autopilot
from synthax.drone.env import CRASH_PENALTY, GOAL_BONUS, OBS_SIZE, DroneEnv
from synthax.drone.scenes import make_scene
from synthax.drone.world import Box3


def test_registered_with_goal_only_spaces():
    env = gym.make("Synthax-Drone-v0", scene="tunnel")
    obs, info = env.reset(seed=0)
    assert env.observation_space.shape == (OBS_SIZE,) == (33,) and env.action_space.shape == (4,)
    assert obs.shape == (33,) and obs.dtype == np.float32 and env.observation_space.contains(obs)
    assert info["max_steps"] > 300 and not info["success"] and info["level_seed"] >= 0
    env.close()


def test_runs_300_steps_inside_the_bounds():
    env = DroneEnv("field_dense")
    rng = np.random.default_rng(0)
    obs, _ = env.reset(seed=1)
    episodes = 1
    for _ in range(300):
        obs, reward, terminated, truncated, info = env.step(rng.uniform(-1, 1, 4))
        assert env.observation_space.contains(obs) and np.isfinite(reward)
        if terminated or truncated:
            obs, _ = env.reset()
            episodes += 1
    assert episodes > 1  # random flying crashes
    env.close()


def test_same_seed_same_episode():
    def run():
        env = DroneEnv("field_easy")
        out = [env.reset(seed=5)[0]]
        for i in range(60):
            obs, reward, *_ = env.step([0.2, 0.1 * np.sin(i), 0.05, 0.0])
            out.append(np.r_[obs, reward])
        env.close()
        return np.concatenate(out)

    assert np.array_equal(run(), run())


def test_level_seed_option_picks_the_scene():
    env = DroneEnv("tunnel")
    _, a = env.reset(options={"level_seed": 60000})
    _, b = env.reset(seed=3, options={"level_seed": 60000})
    assert a["scene_hash"] == b["scene_hash"] and a["level_seed"] == 60000
    env.close()


def test_the_observation_holds_no_path():
    base = dataclasses.replace(make_scene("field_easy", 0), boxes=())
    far = Box3("far", "wall", (12.0, 4.0), (0.2, 3.0), 0.0, 3.0)  # beyond ray range from the start
    other = dataclasses.replace(base, boxes=(far,))
    a, b = Autopilot(base).waypoints, Autopilot(other).waypoints
    assert a.shape != b.shape or not np.allclose(a, b)  # the far wall changes the plan
    obs = []
    for scene in (base, other):
        env = DroneEnv(scene)
        obs.append(env.reset(seed=0)[0])
        env.close()
    assert np.array_equal(obs[0], obs[1])
    source = pathlib.Path(env_module.__file__).read_text(encoding="utf-8")
    assert "autopilot" not in source and "occupancy" not in source


def test_crash_and_goal_rewards_and_ends():
    env = DroneEnv("field_easy")
    env.reset(seed=0)
    for _ in range(40):
        env.step([0.4, 0, 0, 0])
    total, info = 0.0, {}
    for _ in range(200):
        _, reward, terminated, truncated, info = env.step([0.8, 0, 0, 0])  # into the ceiling
        total = reward
        if terminated:
            break
    assert info["collided"] and info["collided_with"] == "arena" and total < -CRASH_PENALTY + 1
    scene = make_scene("field_easy", 0)
    env = DroneEnv(scene)
    env.reset(seed=0)
    pilot = Autopilot(scene)
    for _ in range(900):
        _, reward, terminated, truncated, info = env.step(pilot.act(env.world.state()))
        if terminated or truncated:
            break
    assert info["success"] and reward > GOAL_BONUS - 1 and not truncated
    env.close()


def test_timeout_scales_with_distance():
    env = DroneEnv("tunnel")
    _, info = env.reset(seed=0)
    distance = info["distance_to_goal"]
    assert info["max_steps"] == int(np.ceil((10.0 + 2.0 * distance) * 30))
    env.close()
