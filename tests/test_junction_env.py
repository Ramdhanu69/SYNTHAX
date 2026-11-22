"""JunctionEnv (Synthax-Junction-v0): contract, determinism, streams, oracle, collisions, limits, pickling."""

import dataclasses
import itertools
import math
import pickle
import subprocess
import sys
import warnings

import gymnasium as gym
import numpy as np
import pybullet as p
import pytest
from gymnasium.utils.env_checker import check_env

import synthax.sim  # noqa: F401  (registers Synthax-Junction-v0)
from synthax.randomization import RandomizationConfig
from synthax.scene import ActorSpec, Behavior, VehicleSpec
from synthax.scene.scenarios import generate_junction
from synthax.sim.car_env import junction_config
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.junction_oracle import JunctionOracle
from synthax.sim.scene_env import FixedSceneSource
from synthax.sim.scene_world import EGO

STRAIGHT_SEED = 40000  # intent straight: the ego drives north at x = -0.275
SCENE_ENV_KEYS = {
    "level_seed", "success", "collided", "collided_with", "actor_collisions", "distance_to_goal",
    "episode_steps", "domain_params", "param_rejections",
}
HARD_LIMITS = {"mass": (0.2, 5.0), "lateral_friction": (0.1, 1.5), "wheel_radius": (0.04, 0.06)}
WORST_SENSING = {"command_delay_steps": 4, "backlash": 0.15, "lidar_noise_std": 0.15, "lidar_dropout": 0.3}


def actions(n, seed=0):
    return np.random.default_rng(seed).uniform(-1.0, 1.0, (n, 2)).astype(np.float32)


def drive(env, level_seed, policy, seed=0, options=None):
    obs, info = env.reset(seed=seed, options={"level_seed": level_seed, **(options or {})})
    observations, total, done = [obs], 0.0, False
    while not done:
        obs, reward, terminated, truncated, info = env.step(policy(obs))
        observations.append(obs)
        total += reward
        done = terminated or truncated
    return info, total, np.array(observations)


def test_check_env_passes_with_warnings_as_errors():
    env = JunctionEnv(traffic_level=(0, 1, 2, 3))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            check_env(env, skip_render_check=True)
    finally:
        env.close()


def test_registered_and_spaces_follow_the_perception():
    env = gym.make("Synthax-Junction-v0", traffic_level=1, perception="tracks")
    assert isinstance(env.unwrapped, JunctionEnv)
    assert env.action_space.shape == (2,)
    env.close()
    for perception, size in (("lidar", 16 + 11), ("tracks", 11 + 12), ("lidar+tracks", 16 + 11 + 12)):
        env = JunctionEnv(2, perception=perception)
        obs, _ = env.reset(seed=0, options={"level_seed": 40002})
        assert env.observation_space.shape == obs.shape == (size,)
        env.close()
    with pytest.raises(ValueError, match="perception"):
        JunctionEnv(perception="radar")
    with pytest.raises(ValueError, match="traffic levels"):
        JunctionEnv(traffic_level=4)


def test_same_seed_gives_the_same_episode():
    config = junction_config(randomization=RandomizationConfig())
    runs = []
    for _ in range(2):
        env = JunctionEnv(3, config=config)
        obs, info = env.reset(seed=7, options={"level_seed": 40011})
        rows = [obs]
        for action in actions(90):
            obs, reward, *_ = env.step(action)
            rows.append(np.append(obs, reward))
        runs.append((rows, info["domain_params"]))
        env.close()
    assert runs[0][1] == runs[1][1]
    for a, b in zip(runs[0][0], runs[1][0]):
        assert np.array_equal(a, b)


def test_observations_stay_in_range_and_info_has_the_junction_keys():
    env = JunctionEnv(3, config=junction_config(randomization=RandomizationConfig()))
    oracle = JunctionOracle(env)
    try:
        for level_seed in (40003, 40004):
            info, _, observations = drive(env, level_seed, oracle)
            assert observations.dtype == np.float32
            assert np.all(np.abs(observations) <= 1.0)
            assert SCENE_ENV_KEYS | {"traffic_level", "intent", "min_clearance"} <= set(info)
            assert info["traffic_level"] == 3 and info["intent"] in ("straight", "left", "right")
            # Level 3 has at least five bots, so some track is filled at some point.
            assert np.count_nonzero(observations[:, -12:]) > 0
        obs, _ = env.reset(seed=1, options={"level_seed": 40005})
        for action in actions(60, seed=1):
            obs, *_ = env.step(action)
            assert env.observation_space.contains(obs)
    finally:
        env.close()


@pytest.mark.parametrize("level", [0, 1, 2, 3])
def test_the_oracle_succeeds_through_the_env(level):
    env = JunctionEnv(level)
    oracle = JunctionOracle(env)
    try:
        for level_seed in (40000, 40001):
            info, total, _ = drive(env, level_seed, oracle)
            assert info["success"] and not info["collided"], (level, level_seed)
            # Return = route progress (the route less its last part inside the goal) - 0.01 per step + 10.
            progress = total - 10.0 + 0.01 * info["episode_steps"]
            assert env._route.length - 0.6 < progress <= env._route.length
    finally:
        env.close()


def test_the_oracle_succeeds_on_the_right_hand_side():
    env = JunctionEnv(2, drive_side="right")
    try:
        info, _, _ = drive(env, 40006, JunctionOracle(env))
        assert info["success"] and env.scene.metadata["drive_side"] == "right"
    finally:
        env.close()


def test_driving_into_a_building_ends_with_a_wall_collision():
    env = JunctionEnv(0)
    try:
        info, total, _ = drive(env, STRAIGHT_SEED, lambda obs: np.array([1.0, 1.0], dtype=np.float32))
        assert info["collided"] and info["collided_with"] == "wall" and not info["success"]
        assert info["episode_steps"] < env.config.max_steps
        assert total < -9.0
    finally:
        env.close()


def test_driving_into_a_parked_bot_ends_with_that_bot():
    base = generate_junction(STRAIGHT_SEED, 0)
    bot = ActorSpec(
        id="bot1",
        vehicle=VehicleSpec("car"),
        pose=(-0.275, -2.5, math.pi / 2),
        behavior=Behavior(type="waypoints", points=((-0.275, -2.5), (-0.275, 4.7)), speed=0.6, start_delay=1000.0),
    )
    env = JunctionEnv(0)
    env.source = FixedSceneSource(dataclasses.replace(base, actors=(bot,)))
    try:
        info, _, observations = drive(env, STRAIGHT_SEED, lambda obs: np.array([0.0, 1.0], dtype=np.float32))
        assert info["collided_with"] == "bot1" and not info["success"]
        assert info["min_clearance"] < 0.01
        # Just before the hit the bot is the first track: dead ahead, closing in.
        x, y, vx, _ = observations[-2][-12:-8]
        assert 0.0 < x < 0.2 and abs(y) < 0.02 and vx < 0.0
    finally:
        env.close()


def test_hard_limit_corners_give_no_nan():
    env = JunctionEnv(2)
    try:
        for values in itertools.product(*HARD_LIMITS.values()):
            params = dict(zip(HARD_LIMITS, values)) | WORST_SENSING
            env.reset(seed=0, options={"level_seed": 40007, "params": params})
            for action in actions(90, seed=2):
                obs, reward, terminated, truncated, _ = env.step(action)
                assert np.all(np.isfinite(obs)) and math.isfinite(reward)
                pose = env.world.pose(EGO)
                assert abs(pose.x) < 5.0 and abs(pose.y) < 5.0, params
                if terminated or truncated:
                    break
    finally:
        env.close()


def test_forced_parameters_reach_the_car():
    env = JunctionEnv(1)
    try:
        _, info = env.reset(seed=3, options={"level_seed": 40008, "params": {"mass": 3.0, "wheel_radius": 0.055}})
        assert info["domain_params"]["mass"] == 3.0
        assert p.getDynamicsInfo(env.world.ego.body, -1, physicsClientId=env.world.client_id)[0] == pytest.approx(3.0)
        assert env.world.ego.params.speed_scale == pytest.approx(0.055 / 0.05)
    finally:
        env.close()


def test_traffic_does_not_change_the_domain_parameters():
    config = junction_config(randomization=RandomizationConfig())
    drawn = []
    for level in (0, 1, 3):
        env = JunctionEnv(level, config=config)
        rows = []
        _, info = env.reset(seed=11, options={"level_seed": 40009})
        rows.append((info["domain_params"], len(env.scene.actors)))
        for level_seed in (40010, 40011):
            _, info = env.reset(options={"level_seed": level_seed})
            rows.append((info["domain_params"], len(env.scene.actors)))
        drawn.append(rows)
        env.close()
    assert drawn[0][0][1] == 0 and drawn[2][0][1] >= 5  # level 0 has no bots, level 3 at least five
    params = [[row[0] for row in env_rows] for env_rows in drawn]
    assert params[0] == params[1] == params[2]
    assert params[0][0] != params[0][1]  # a new episode draws new parameters


_CHILD = """
import pickle, sys
import gymnasium as gym
import numpy as np
import synthax.sim
kwargs = pickle.loads(sys.stdin.buffer.read())
env = gym.make("Synthax-Junction-v0", **kwargs)
obs, _ = env.reset(seed=4, options={"level_seed": 40012})
for _ in range(30):
    obs, *_ = env.step(np.array([0.3, 0.8], dtype=np.float32))
env.close()
sys.stdout.buffer.write(pickle.dumps(obs))
"""


def test_survives_a_spawn_style_round_trip():
    kwargs = {"traffic_level": (1, 3), "drive_side": "right", "perception": "lidar+tracks",
              "config": junction_config(randomization=RandomizationConfig(scale_k=3.0))}
    child = subprocess.run([sys.executable, "-c", _CHILD], input=pickle.dumps(kwargs), capture_output=True, check=True)
    env = gym.make("Synthax-Junction-v0", **kwargs)
    obs, _ = env.reset(seed=4, options={"level_seed": 40012})
    for _ in range(30):
        obs, *_ = env.step(np.array([0.3, 0.8], dtype=np.float32))
    env.close()
    assert np.array_equal(obs, pickle.loads(child.stdout))
