"""Hidden effects (HRP wind and motor vibration): opt-in, seeded, not in the registry."""

import math
from dataclasses import fields

import numpy as np
import pybullet as p

from synthax.actuators import HiddenEffects
from synthax.engine import Level, Pose2D, World
from synthax.env import EnvConfig, SynthaxEnv
from synthax.randomization import DomainParams, default_registry


def trajectory(config: EnvConfig, seed: int = 3, steps: int = 120) -> list[bytes]:
    env = SynthaxEnv(config)
    obs, _ = env.reset(seed=seed, options={"level_seed": seed})
    actions = np.random.default_rng(seed).uniform(-1.0, 1.0, (steps, 2))
    out = [obs.tobytes()]
    for action in actions:
        obs, reward, terminated, truncated, _ = env.step(action)
        out.append(obs.tobytes() + np.float64(reward).tobytes())
        if terminated or truncated:
            obs, _ = env.reset()
            out.append(obs.tobytes())
    env.close()
    return out


def test_off_by_default():
    assert EnvConfig().hidden_effects is None


def test_zero_strength_is_bit_identical_to_off():
    zero = HiddenEffects(wind_fraction=0.0, gust_amplitude=0.0, vibration_std=0.0)
    assert trajectory(EnvConfig(hidden_effects=zero)) == trajectory(EnvConfig())


def test_on_changes_trajectory_and_same_seed_repeats():
    on = EnvConfig(hidden_effects=HiddenEffects())
    assert trajectory(on) != trajectory(EnvConfig())
    assert trajectory(on) == trajectory(on)


def test_not_in_registry():
    names = {spec.name for spec in default_registry()} | {f.name for f in fields(DomainParams)}
    for f in fields(HiddenEffects):
        assert f.name not in names


def test_push_applies_the_force():
    level = Level(0, 10.0, (), Pose2D(2.0, 5.0, 0.0), (8.0, 5.0))
    with World() as world:
        world.load(level)
        # PyBullet's default linear damping would slow the body; remove it to check F t / m exactly.
        p.changeDynamics(world._require_robot(), -1, linearDamping=0.0, physicsClientId=world.client_id)
        world.step(10)  # settle on the ground
        for _ in range(240):
            world.push(0.0, 2.0)
            world.step()
        (vx, vy, _), _ = p.getBaseVelocity(world._require_robot(), physicsClientId=world.client_id)
    # Frictionless ground, 1 kg: 2 N for 1 s gives 2 m/s.
    assert math.isclose(vy, 2.0, rel_tol=0.02)
    assert abs(vx) < 0.01


def test_vibration_has_configured_std():
    env = SynthaxEnv(EnvConfig(hidden_effects=HiddenEffects(wind_fraction=0.0, vibration_std=0.15)))
    env.reset(seed=0, options={"level_seed": 0})
    c = env.config
    scale = c.wheel_radius * c.max_wheel_speed
    per_step = {}  # one command per control step, recovered from speed and yaw rate

    def record(speed, yaw_rate):
        mean, half_diff = speed / scale, yaw_rate * c.track_width / (2.0 * scale)
        per_step[env._steps] = (mean - half_diff, mean + half_diff)

    env._actuate = record
    for _ in range(2000):
        env.step(np.zeros(2))
    noise = np.array(list(per_step.values())).ravel()
    assert abs(noise.mean()) < 0.01
    assert math.isclose(noise.std(), 0.15, rel_tol=0.05)
    env.close()
