"""Extra junction bots: slot generation, determinism, and the drivers that move them."""

import math

import numpy as np
import pytest

from synthax.scene import scene_hash, validate_scene
from synthax.scene.scenarios import JunctionConfig, generate_junction
from synthax.scene.scenarios.junction import BOT_ARMS, BOT_SLOTS, MAX_EXTRA_BOTS, add_extra_bots
from synthax.sim.actors import WorldView
from synthax.sim.junction_bots import DrivenBot, bot_observation
from synthax.sim.junction_env import JunctionEnv

CAR_LENGTH = 0.5


def test_no_extra_bots_is_the_same_scene():
    scene = generate_junction(40000, 2)
    assert add_extra_bots(scene, ()) is scene
    env = JunctionEnv(2, extra_bots=())
    try:
        env.reset(seed=0, options={"level_seed": 40000})
        assert scene_hash(env.scene) == scene_hash(scene)
    finally:
        env.close()


@pytest.mark.parametrize("side", ["left", "right"])
@pytest.mark.parametrize("level", [0, 1, 2, 3])
def test_extra_bots_take_free_slots_without_overlapping_traffic(level, side):
    for seed in range(40000, 40020):
        base = generate_junction(seed, level, JunctionConfig(drive_side=side))
        free = len(BOT_ARMS) * len(BOT_SLOTS) - len(base.actors)
        n = min(MAX_EXTRA_BOTS, free)
        scene = add_extra_bots(base, ["path", "blank", "oracle", "model:npz:x"][:n])
        validate_scene(scene)
        extras = [a for a in scene.actors if a.id.startswith("extra")]
        assert [a.id for a in extras] == [f"extra{i + 1}" for i in range(n)]
        assert scene.metadata["extra_bots"] == {f"extra{i + 1}": d for i, d in enumerate(["path", "blank", "oracle", "model:npz:x"][:n])}
        others = [a.pose for a in scene.actors if not a.id.startswith("extra")] + [scene.ego.pose]
        for i, extra in enumerate(extras):
            assert set(scene.metadata["bots"][extra.id]) == {"from", "to", "turn"}
            for pose in others + [e.pose for e in extras[:i]]:
                assert math.dist(extra.pose[:2], pose[:2]) > CAR_LENGTH + 0.3, (seed, extra.id)
            assert extra.behavior.points[0] == extra.pose[:2]
            assert scene.metadata["bots"][extra.id]["from"] != "south"


def test_extra_bots_are_deterministic_and_limited():
    base = generate_junction(40007, 1)
    a, b = add_extra_bots(base, ["path", "blank"]), add_extra_bots(generate_junction(40007, 1), ["path", "blank"])
    assert scene_hash(a) == scene_hash(b)
    assert scene_hash(add_extra_bots(base, ["path", "path"])) != scene_hash(a)  # the drivers are part of the scene
    assert [x.pose for x in a.actors] == [x.pose for x in add_extra_bots(base, ["oracle", "oracle"]).actors]
    with pytest.raises(ValueError, match="at most 4"):
        add_extra_bots(base, ["path"] * 5)
    with pytest.raises(ValueError, match="non-empty"):
        add_extra_bots(base, ["path", ""])
    with pytest.raises(ValueError, match="without extra bots"):
        add_extra_bots(a, ["path"])
    full = next(s for s in (generate_junction(seed, 3) for seed in range(40000, 40100)) if len(s.actors) == 6)
    with pytest.raises(ValueError, match="no free start slot for extra bot 4"):
        add_extra_bots(full, ["blank"] * 4)


def run(extra, steps, policy=None):
    env = JunctionEnv(0, extra_bots=extra)
    try:
        env.reset(seed=0, options={"level_seed": 40000})
        bots = {a.id: a for a in env.actors}
        if policy:
            for bot in bots.values():
                if isinstance(bot, DrivenBot) and bot.driver.startswith("model:"):
                    bot.policy = policy
        start = {vid: env.world.pose(vid) for vid in bots}
        for _ in range(steps):
            _, _, terminated, _, info = env.step(np.zeros(2, dtype=np.float32))
            assert not terminated, info
        end = {vid: env.world.pose(vid) for vid in bots}
        return bots, start, end, info, env.observation_space.shape
    finally:
        env.close()


def test_drivers_move_the_extra_bots():
    seen = []
    bots, start, end, info, shape = run(("path", "blank", "oracle", "model:npz:x"), 120, lambda obs: seen.append(obs.shape) or np.array([0.0, 0.6]))
    moved = {vid: math.dist((start[vid].x, start[vid].y), (end[vid].x, end[vid].y)) for vid in bots}
    assert moved["extra2"] < 1e-3 and bots["extra2"].status == "waiting for a driver"
    assert moved["extra1"] > 1.0 and moved["extra3"] > 1.0 and moved["extra4"] > 1.0
    assert type(bots["extra3"]).__name__ == "TrafficCar"
    assert seen and set(seen) == {shape}


def test_path_blank_and_oracle_bots_share_the_junction_without_crashing():
    bots, _, _, info, _ = run(("path", "blank", "oracle"), 300)
    assert info["actor_collisions"] == 0


def test_a_model_bot_without_a_policy_waits():
    bots, start, end, _, _ = run(("model:npz:x",), 30)
    assert math.dist((start["extra1"].x, start["extra1"].y), (end["extra1"].x, end["extra1"].y)) < 1e-3
    assert bots["extra1"].status == "stopped"


def test_bot_observation_matches_the_ego_observation():
    env = JunctionEnv(2)
    try:
        env.reset(seed=0, options={"level_seed": 40003})
        for k in range(40):
            obs, *_ = env.step(np.array([0.2 * math.sin(k / 5), 0.5], dtype=np.float32))
        view = WorldView(env.world, 40 / env.config.control_hz)
        mine = bot_observation(view, "ego", env.perception, env.config, env._route, env._progress, env.scene.metadata["intent"], env._prev_action)
        np.testing.assert_allclose(mine, obs, atol=1e-6)
    finally:
        env.close()
