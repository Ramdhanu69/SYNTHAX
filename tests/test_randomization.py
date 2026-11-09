"""Domain randomization: registry, sampler, streams, guard, parameter effects, actuator and LiDAR models."""

import logging
import warnings
from dataclasses import replace

import gymnasium as gym
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env

import synthax  # noqa: F401  (registers Synthax-v0)
from synthax.env import EnvConfig, SynthaxEnv
from synthax.actuators import Backlash, DelayLine
from synthax.randomization import DomainParams, ParamSampler, ParamSpec, RandomizationConfig, default_registry
from synthax.randomization.guard import check, run_probe
from synthax.sensors import corrupt_lidar

ON = EnvConfig(randomization=RandomizationConfig())


@pytest.fixture
def make_env():
    envs = []

    def make(config=None):
        envs.append(SynthaxEnv(config))
        return envs[-1]

    yield make
    for e in envs:
        e.close()


# ------------------------------------------------------------------ registry


def test_default_registry_is_valid_and_matches_domain_params():
    registry = default_registry()  # ParamSpec validates low <= nominal <= high inside the hard limits
    assert [s.name for s in registry] == list(DomainParams.__dataclass_fields__)


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(nominal=3.0),  # outside [low, high]
        dict(low=0.0, hard_min=0.1),  # training range outside the hard limits
        dict(dist="gaussian"),
        dict(kind="long"),
        dict(dist="loguniform", low=0.0, nominal=0.0, hard_min=0.0),  # log of zero
        dict(kind="int", nominal=1, low=0.5, high=2, hard_min=0, hard_max=3),  # fractional int bound
    ],
)
def test_param_spec_rejects_bad_values(kwargs):
    good = dict(
        name="x", unit="-", nominal=1.0, low=0.5, high=2.0, hard_min=0.1, hard_max=5.0, dist="uniform", kind="float"
    )
    with pytest.raises(ValueError):
        ParamSpec(**{**good, **kwargs})


def test_sampler_rejects_registry_with_wrong_names():
    with pytest.raises(ValueError):
        ParamSampler(default_registry()[:-1], np.random.default_rng(0))


def test_range_at_scales_from_nominal():
    mass, friction, _, delay, *_ = default_registry()
    assert mass.range_at(0) == (1.0, 1.0)
    assert mass.range_at(1) == (0.5, 2.0)
    assert mass.range_at(2) == pytest.approx((0.25, 4.0))  # log space: ratios double their exponent
    assert mass.range_at(100) == (0.2, 5.0)  # clipped to the hard limits
    assert friction.range_at(0.5) == pytest.approx((0.6, 1.0))
    assert friction.range_at(100) == (0.1, 1.5)
    assert delay.range_at(0) == (0, 0)
    assert delay.range_at(0.5) == (0, 1)
    assert delay.range_at(1.2) == (0, 3)  # rounds outward: 2.4 -> 3
    assert delay.range_at(100) == (0, 4)
    with pytest.raises(ValueError):
        mass.range_at(-0.1)


@pytest.mark.parametrize("k", [0.0, 0.5, 1.0, 2.0, 50.0])
def test_samples_stay_inside_range_at_k(k):
    registry = default_registry()
    sampler = ParamSampler(registry, np.random.default_rng(1))
    for _ in range(200):
        values = sampler.sample(k).to_dict()
        for spec in registry:
            lo, hi = spec.range_at(k)
            assert lo <= values[spec.name] <= hi
            assert spec.hard_min <= values[spec.name] <= spec.hard_max
    assert isinstance(values["command_delay_steps"], int)


def test_scale_zero_gives_nominal():
    sampler = ParamSampler(default_registry(), np.random.default_rng(1))
    assert sampler.sample(0.0) == sampler.nominal()


def test_sampling_uses_the_whole_range():
    sampler = ParamSampler(default_registry(), np.random.default_rng(2))
    draws = [sampler.sample(1.0) for _ in range(500)]
    assert {d.command_delay_steps for d in draws} == {0, 1, 2}
    masses = np.array([d.mass for d in draws])
    assert masses.min() < 0.55 and masses.max() > 1.8
    assert np.exp(np.log(masses).mean()) == pytest.approx(1.0, abs=0.08)  # loguniform: geometric mean is nominal


# --------------------------------------------------------------------- streams


def param_sequence(env, seed, n):
    env.reset(seed=seed)
    out = []
    for _ in range(n):
        _, info = env.reset()
        out.append(info["domain_params"])
    return out


def test_same_seed_gives_same_parameter_sequence(make_env):
    a = param_sequence(make_env(ON), 7, 50)
    b = param_sequence(make_env(ON), 7, 50)
    c = param_sequence(make_env(ON), 8, 50)
    assert a == b
    assert a != c
    assert len({p["mass"] for p in a}) == 50


def test_randomization_does_not_change_the_level_sequence(make_env):
    def levels(env):
        env.reset(seed=11)
        return [env.reset()[1]["level_seed"] for _ in range(30)]

    assert levels(make_env()) == levels(make_env(ON))


def test_forcing_params_does_not_shift_the_streams(make_env):
    plain, forced = make_env(ON), make_env(ON)
    plain.reset(seed=5)
    forced.reset(seed=5)
    for i in range(10):
        obs_a, info_a = plain.reset()
        options = {"params": {"mass": 1.5}} if i == 3 else None
        obs_b, info_b = forced.reset(options=options)
        if i == 3:
            assert info_b["domain_params"]["mass"] == 1.5
        else:
            assert info_a["domain_params"] == info_b["domain_params"]
            assert np.array_equal(obs_a, obs_b)


def test_noise_is_reproducible_and_changes_between_episodes(make_env):
    noisy = {"params": {"lidar_noise_std": 0.1}}

    def first_obs(env):
        env.reset(seed=3, options=noisy)
        a = env.step(np.zeros(2, dtype=np.float32))[0]
        env.reset(options=noisy)
        return a, env.step(np.zeros(2, dtype=np.float32))[0]

    (a1, b1), (a2, b2) = first_obs(make_env()), first_obs(make_env())
    assert np.array_equal(a1, a2) and np.array_equal(b1, b2)
    assert not np.array_equal(a1[:16], b1[:16])


# ------------------------------------------------------------ env integration


def test_off_means_nominal_and_info_has_params(make_env):
    env = make_env()
    _, info = env.reset(seed=0)
    nominal = ParamSampler(default_registry(), np.random.default_rng(0)).nominal().to_dict()
    assert info["domain_params"] == nominal
    assert info["param_rejections"] == 0
    _, _, _, _, info = env.step(np.zeros(2, dtype=np.float32))
    assert info["domain_params"] == nominal and info["param_rejections"] == 0


def test_randomized_info_changes_per_episode(make_env):
    env = make_env(ON)
    _, a = env.reset(seed=0)
    _, b = env.reset()
    assert a["domain_params"] != b["domain_params"]
    assert set(a["domain_params"]) == set(DomainParams.__dataclass_fields__)


def test_params_option_accepts_object_and_partial_dict(make_env):
    env = make_env()
    forced = DomainParams(2.0, 0.5, 0.055, 1, 0.01, 0.02, 0.03)
    _, info = env.reset(seed=0, options={"params": forced})
    assert info["domain_params"] == forced.to_dict()
    _, info = env.reset(options={"params": {"mass": 3.0}})
    assert info["domain_params"]["mass"] == 3.0 and info["domain_params"]["lateral_friction"] == 0.8
    with pytest.raises(TypeError):
        env.reset(options={"params": {"colour": 1}})


def run_ahead(env, options, steps):
    env.reset(seed=0, options={"level_seed": 4, **options})
    for _ in range(steps):
        obs, *_ = env.step(np.ones(2, dtype=np.float32))
    return obs, env.world.robot_pose()


def test_wheel_radius_changes_real_speed_but_not_observation_scaling(make_env):
    env = make_env()
    _, small = run_ahead(env, {"params": {"wheel_radius": 0.04}}, 15)
    obs, big = run_ahead(env, {"params": {"wheel_radius": 0.06}}, 15)
    start = env.level.start
    assert np.hypot(big.x - start.x, big.y - start.y) > 1.3 * np.hypot(small.x - start.x, small.y - start.y)
    assert obs[19] == 1.0  # 1.2 m/s against the nominal 1.0 m/s bound: clipped


def test_mass_and_friction_reach_the_physics(make_env):
    env = make_env()
    light, _ = run_ahead(env, {"params": {"mass": 0.5}}, 5)
    heavy, _ = run_ahead(env, {"params": {"mass": 5.0}}, 5)
    assert light[19] > heavy[19] + 0.3  # forward speed after 5 steps
    assert env.world._robot_params.mass == 5.0
    run_ahead(env, {"params": {"lateral_friction": 0.3}}, 1)
    assert env.world._robot_params.lateral_friction == 0.3


def test_sensor_noise_never_touches_the_true_state(make_env):
    env = make_env()
    options = {"level_seed": 6}
    rng = np.random.default_rng(0)
    actions = rng.uniform(-1, 1, size=(40, 2)).astype(np.float32)
    traces = []
    for params in ({}, {"lidar_noise_std": 0.15, "lidar_dropout": 0.3}):
        env.reset(seed=0, options={**options, "params": params})
        trace = []
        for a in actions:
            obs, reward, terminated, truncated, info = env.step(a)
            trace.append((obs[16:], reward, info["distance_to_goal"], info["collided"]))
            if terminated or truncated:
                break
        traces.append(trace)
    clean, noisy = traces
    assert len(clean) == len(noisy) > 5
    for (obs_a, *rest_a), (obs_b, *rest_b) in zip(clean, noisy):
        assert np.array_equal(obs_a, obs_b) and rest_a == rest_b


def test_check_env_passes_with_randomization_on():
    e = gym.make("Synthax-v0", config=ON)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            check_env(e.unwrapped)
    finally:
        e.close()


# ------------------------------------------------------------------ LiDAR model


def test_noise_has_requested_mean_and_std():
    rng = np.random.default_rng(0)
    truth = np.full(200_000, 3.0)
    out = corrupt_lidar(truth, 6.0, 0.05, 0.0, rng)
    assert out.mean() == pytest.approx(3.0, abs=0.001)
    assert out.std() == pytest.approx(0.05, rel=0.01)
    assert np.all(truth == 3.0)  # input untouched


def test_noise_is_clipped_to_the_sensor_range():
    rng = np.random.default_rng(0)
    out = corrupt_lidar(np.array([0.0] * 1000 + [6.0] * 1000), 6.0, 0.15, 0.0, rng)
    assert out.min() >= 0.0 and out.max() <= 6.0


def test_dropout_rate_and_value():
    rng = np.random.default_rng(0)
    out = corrupt_lidar(np.full(200_000, 2.0), 6.0, 0.0, 0.1, rng)
    dropped = out == 6.0
    assert dropped.mean() == pytest.approx(0.1, abs=0.004)
    assert np.all(out[~dropped] == 2.0)


def test_zero_noise_and_dropout_leave_distances_alone_and_draw_nothing():
    rng = np.random.default_rng(0)
    truth = np.array([1.0, 2.0, 3.0])
    assert np.array_equal(corrupt_lidar(truth, 6.0, 0.0, 0.0, rng), truth)
    assert rng.random() == np.random.default_rng(0).random()


# ------------------------------------------------------------- validity guard

NOMINAL = ParamSampler(default_registry(), np.random.default_rng(0)).nominal()


def bad_registry():
    """Mass up to 200 kg and friction down to 0.001: many draws cannot move the robot."""
    specs = {s.name: s for s in default_registry()}
    specs["mass"] = replace(specs["mass"], high=200.0, hard_max=200.0)
    specs["lateral_friction"] = replace(specs["lateral_friction"], low=0.001, hard_min=0.001)
    return tuple(specs.values())


def test_guard_accepts_nominal_and_rejects_unphysical_values():
    assert check(NOMINAL) == (True, "")
    for change in ({"mass": float("nan")}, {"mass": 0.0}, {"wheel_radius": -0.05}, {"command_delay_steps": 1.5},
                   {"lidar_dropout": 1.2}, {"backlash": 2.0}, {"mass": 200.0}, {"lateral_friction": 0.001}):
        ok, reason = check(replace(NOMINAL, **change))
        assert not ok and reason, change


def test_probe_measures_motion():
    good = run_probe(NOMINAL)
    assert good["finite"] and good["max_tilt_deg"] < 1.0
    assert good["speed_fraction"] > 0.9 and good["yaw_fraction"] > 0.9
    assert check(NOMINAL, probe=True) == (True, "")
    heavy = run_probe(replace(NOMINAL, mass=200.0))
    assert heavy["finite"] and heavy["speed_fraction"] < 0.5


def test_default_registry_has_no_rejections_over_1000_draws():
    sampler = ParamSampler(default_registry(), np.random.default_rng(0))
    assert sum(sampler.sample_valid(max_redraws=0)[1] for _ in range(1000)) == 0


def test_bad_registry_rejections_are_logged_and_accepted_sets_stay_finite(caplog, make_env):
    sampler = ParamSampler(bad_registry(), np.random.default_rng(0))
    with caplog.at_level(logging.WARNING, logger="synthax.randomization.sampler"):
        draws = [sampler.sample_valid(max_redraws=100) for _ in range(20)]
    rejections = sum(n for _, n in draws)
    assert rejections > 0
    assert len(caplog.records) == rejections
    assert "rejected domain parameters" in caplog.records[0].getMessage()
    env = make_env()
    for params, _ in draws[:5]:
        assert check(params)[0]
        env.reset(seed=0, options={"level_seed": 3, "params": params})
        for _ in range(60):
            obs, *_ = env.step(np.ones(2, dtype=np.float32))
            pose = env.world.robot_pose()
            assert np.all(np.isfinite(obs)) and np.isfinite([pose.x, pose.y, pose.yaw]).all()


def test_sampler_raises_after_max_redraws(caplog):
    heavy = ParamSpec("mass", "kg", 150.0, 150.0, 200.0, 150.0, 200.0, "loguniform", "float")
    sampler = ParamSampler((heavy,) + default_registry()[1:], np.random.default_rng(0))
    with caplog.at_level(logging.WARNING), pytest.raises(RuntimeError):
        sampler.sample_valid(max_redraws=3)
    assert len(caplog.records) == 4  # the first draw and three redraws


def test_env_counts_rejections_in_info(make_env, monkeypatch):
    monkeypatch.setattr("synthax.env.synthax_env.default_registry", bad_registry)
    env = make_env(EnvConfig(randomization=RandomizationConfig(max_redraws=100)))
    counts = []
    for seed in range(5):
        _, info = env.reset(seed=seed)
        _, _, _, _, step_info = env.step(np.zeros(2, dtype=np.float32))
        assert step_info["param_rejections"] == info["param_rejections"]
        assert check(DomainParams(**info["domain_params"]))[0]
        counts.append(info["param_rejections"])
    assert sum(counts) > 0


# ------------------------------------------------------------ actuator models


def test_delay_line_is_a_zero_filled_fifo():
    delay = DelayLine(2)
    outputs = [delay(np.array([v, -v], dtype=np.float32)) for v in (1.0, 2.0, 3.0, 4.0)]
    assert [o.tolist() for o in outputs] == [[0, 0], [0, 0], [1, -1], [2, -2]]
    x = np.ones(2, dtype=np.float32)
    assert DelayLine(0)(x) is x


@pytest.mark.parametrize("n", [0, 1, 2, 4])
def test_delayed_step_shows_in_motion_exactly_n_steps_later(make_env, n):
    env = make_env()
    env.reset(seed=0, options={"level_seed": 4, "params": {"command_delay_steps": n}})
    for _ in range(3):
        env.step(np.zeros(2, dtype=np.float32))
    speeds = []
    for _ in range(n + 1):
        obs, *_ = env.step(np.ones(2, dtype=np.float32))
        assert obs[21] == obs[22] == 1.0  # the previous action is the issued one, not the delayed one
        speeds.append(env.world.robot_velocity()[0])
    assert all(abs(v) < 1e-3 for v in speeds[:n])
    assert speeds[n] > 0.1


def test_delay_line_restarts_empty_every_episode(make_env):
    env = make_env()
    env.reset(seed=0, options={"level_seed": 4, "params": {"command_delay_steps": 2}})
    for _ in range(5):
        env.step(np.ones(2, dtype=np.float32))
    env.reset(seed=0, options={"level_seed": 4, "params": {"command_delay_steps": 2}})
    env.step(np.ones(2, dtype=np.float32))
    assert abs(env.world.robot_velocity()[0]) < 1e-3


def test_backlash_is_a_play_operator():
    play = Backlash(0.2, size=1)
    inputs = [1.0, 0.95, 0.85, 0.5, 0.55, -1.0, 0.0]
    expected = [0.9, 0.9, 0.9, 0.6, 0.6, -0.9, -0.1]
    for x, want in zip(inputs, expected):
        assert play(np.array([x]))[0] == pytest.approx(want)


def test_zero_backlash_passes_the_command_through():
    play = Backlash(0.0)
    for x in np.random.default_rng(0).uniform(-1, 1, size=(20, 2)).astype(np.float32):
        assert np.array_equal(play(x), x)


def test_backlash_lowers_the_steady_speed(make_env):
    env = make_env()
    obs, _ = run_ahead(env, {"params": {"backlash": 0.15}}, 45)
    assert env.world.robot_velocity()[0] == pytest.approx(1.0 - 0.15 / 2.0, abs=0.01)
    assert obs[21] == obs[22] == 1.0
