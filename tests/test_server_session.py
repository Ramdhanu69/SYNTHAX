"""``synthax.server.session.SimSession``."""

import numpy as np
import pytest

from synthax.scene import load_scene
from synthax.server.session import JunctionSpec, SimSession


def random_driver(env, seed):
    rng = np.random.default_rng(seed)
    return lambda obs: rng.uniform(-1.0, 1.0, size=env.action_space.shape).astype(np.float32)


def forward_driver(env, seed):
    return lambda obs: np.array([0.8, 0.8], dtype=np.float32)


@pytest.fixture(scope="module")
def corridor():
    return load_scene("scenes/corridor.json")


def _run(scene, seed, n=40):
    s = SimSession(scene, seed=seed, driver=random_driver, driver_name="random")
    s.step(n)
    poses = s.env.world.snapshot()
    s.close()
    return poses


def test_deterministic_for_a_seed(corridor):
    assert _run(corridor, 3) == _run(corridor, 3)
    assert _run(corridor, 3) != _run(corridor, 4)


def test_reset_restores_the_start_and_reseeds(corridor):
    s = SimSession(corridor, seed=1, driver=random_driver)
    start = s.env.world.snapshot()
    s.step(25)
    first = s.env.world.snapshot()
    s.reset()
    assert s.steps == 0 and s.env.world.snapshot() == start
    s.step(25)
    assert s.env.world.snapshot() == first
    s.reset(seed=2)
    assert s.seed == 2
    s.close()


def test_step_stops_at_the_episode_end(corridor):
    s = SimSession(corridor, seed=0, driver=forward_driver)
    ran = s.step(2000)
    assert s.done and ran == s.steps < 2000
    assert s.step(5) == 0
    s.play()
    assert not s.running
    s.close()


def test_play_pause_speed_and_clocked_advance(corridor):
    s = SimSession(corridor, seed=0)
    assert s.due(now=100.0) == 0  # paused
    s.play(now=100.0)
    assert s.due(now=100.5) == 15  # 30 Hz
    assert s.advance(now=100.5) == 15
    assert s.advance(now=100.5) == 0  # nothing new is due: no double stepping
    s.set_speed(4.0, now=100.5)
    assert s.advance(now=101.0) == 60
    s.pause()
    assert s.advance(now=200.0) == 0
    s.play(now=300.0)
    assert s.advance(now=320.0) == 120  # catch-up cap
    assert s.advance(now=320.0) == 0
    with pytest.raises(ValueError):
        s.set_speed(0.0)
    with pytest.raises(ValueError):
        s.set_speed(50.0)
    s.close()


def test_driver_switch_and_junction_source():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=2), seed=5)
    assert s.env.action_space.shape == (2,)
    assert len(s.env.scene.actors) >= 3
    s.set_driver(random_driver, "random")
    assert s.driver_name == "random"
    s.step(10)
    assert s.steps == 10
    s.set_source(JunctionSpec(level_seed=1, traffic_level=0))
    assert s.steps == 0 and len(s.env.scene.actors) == 0
    s.close()


def test_car_scene_uses_the_car_env():
    from synthax.scene.scenarios import generate_junction

    s = SimSession(generate_junction(7, 1), seed=0)
    assert type(s.env).__name__ == "CarSceneEnv"
    s.step(3)
    s.close()
    with pytest.raises(TypeError):
        SimSession("corridor")
