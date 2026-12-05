"""``synthax.server.drivers``: the driver registry."""

import sys
from dataclasses import replace

import numpy as np
import pytest

from synthax.scene import load_scene
from synthax.scene.scenarios import generate_junction
from synthax.server.drivers import DriverError, make_driver, vecnormalize_path
from synthax.server.session import JunctionSpec, SimSession


@pytest.fixture(scope="module")
def corridor():
    return load_scene("scenes/corridor.json")


def test_zero_and_random(corridor):
    s = SimSession(corridor, driver=make_driver("zero"))
    s.step(1)
    assert not s.action.any()
    actions = []
    for _ in range(2):
        s.set_driver(make_driver("random"), "random")
        actions.append([s.policy(s.observation) for _ in range(5)])
    assert np.array_equal(actions[0], actions[1])
    assert all(-1.0 <= a.min() and a.max() <= 1.0 and a.shape == (2,) for a in actions[0])
    s.close()


def test_oracle_drives_a_scene_to_its_goal(corridor):
    s = SimSession(corridor, driver=make_driver("oracle"), driver_name="oracle")
    s.step(900)
    assert s.done and s.info["success"]
    s.close()


def test_oracle_on_a_junction_and_without_a_route():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=0), driver=make_driver("oracle"))
    start = s.info["distance_to_goal"]
    s.step(60)
    assert s.info["distance_to_goal"] < start - 0.5 and not s.info["collided"]
    s.close()
    bare = generate_junction(3, 0)
    bare = replace(bare, paths=tuple(p for p in bare.paths if p.id != "ego_route"))
    with pytest.raises(DriverError, match="ego_route"):
        SimSession(bare, driver=make_driver("oracle"))


def test_bad_names(tmp_path):
    for bad in ("", "fast", "policy:", "policy:x.txt", 3):
        with pytest.raises(DriverError):
            make_driver(bad)
    with pytest.raises(DriverError, match="no model file"):
        make_driver(f"policy:{tmp_path / 'missing.zip'}")


def test_policy_without_torch_gives_a_clear_error(tmp_path, monkeypatch):
    model = tmp_path / "model.zip"
    model.write_bytes(b"PK")
    monkeypatch.setitem(sys.modules, "stable_baselines3", None)
    with pytest.raises(DriverError, match="torch and stable-baselines3"):
        make_driver(f"policy:{model}")


def test_vecnormalize_names(tmp_path):
    pairs = (
        ("model.zip", "vecnormalize.pkl"),
        ("best_model.zip", "best_vecnormalize.pkl"),
        ("model_2000_steps.zip", "model_vecnormalize_2000_steps.pkl"),
        ("other.zip", "other_vecnormalize.pkl"),
    )
    for k, (model, stats) in enumerate(pairs):
        d = tmp_path / str(k)
        d.mkdir()
        assert vecnormalize_path(d / model) is None
        (d / stats).write_bytes(b"")
        assert vecnormalize_path(d / model) == d / stats


def test_path_follower_drives_a_junction_and_says_what_it_does(corridor):
    from synthax.server.drivers import driver_status

    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=0), driver=make_driver("path"), driver_name="path")
    start = s.info["distance_to_goal"]
    s.step(60)
    assert s.info["distance_to_goal"] < start - 0.5 and not s.info["collided"]
    assert driver_status(s.policy, s.info) in ("following the route", "slowing for a bend", "slowing for an obstacle ahead")
    s.close()
    with pytest.raises(DriverError, match="car"):
        SimSession(corridor, driver=make_driver("path"))
