"""Goal-only models (Synthax-Goal-v0) in live sessions: synthax.sim.goal_seat, the registry and the server."""

import json

import numpy as np
import pytest
from server_helpers import Live

from synthax.env import EnvConfig
from synthax.models.adapter import ModelError, now_iso
from synthax.models.numpy_mlp import NumpyMLP
from synthax.models.registry import ModelRegistry
from synthax.scene.custom import build_scene
from synthax.server.drivers import model_driver
from synthax.server.session import JunctionSpec, SimSession
from synthax.sim.car_env import CarSceneEnv, junction_config
from synthax.sim.goal_env import CustomSource, GoalEnv, JunctionGoalSource
from synthax.sim.goal_seat import GoalDriver, _BotSeat, goal_problem
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.scene_env import FixedSceneSource
from synthax.sim.scene_world import EGO
from test_goal_env import NARROW_GAP

RUN = "app-test-20261206-120000"


def goal_model(obs_dim=24, seed=0, name="tiny goal"):
    rng = np.random.default_rng(seed)
    manifest = {"name": name, "env_id": "Synthax-Goal-v0", "source": "test", "obs_dim": obs_dim, "action_dim": 2,
                "action_low": [-1.0, -1.0], "action_high": [1.0, 1.0], "obs_norm": None, "created": now_iso()}
    layers = [(rng.normal(0, 0.5, (obs_dim, 16)), np.zeros(16)), (rng.normal(0, 0.3, (16, 2)), np.array([0.0, 0.7]))]
    return NumpyMLP(manifest, layers, "tanh")


@pytest.fixture
def folders(tmp_path):
    models, runs = tmp_path / "models", tmp_path / "runs"
    models.mkdir()
    goal_model(24).save(models / "goal24.npz")
    goal_model(36, 1).save(models / "goal36.npz")
    (models / "goal36.json").write_text(json.dumps({"map_name": "junction", "steps": 1234, "run_dir": "x"}))
    (runs / RUN / "milestones").mkdir(parents=True)
    goal_model(36, 2).save(runs / RUN / "latest.npz")
    goal_model(36, 3).save(runs / RUN / "milestones" / "00_untrained.npz")
    return models, runs


def drive_both(goal_env, other_env, model, seed, level_seed, steps):
    """Step a GoalEnv and another car env with the same actions; the driver's view must match GoalEnv's."""
    obs, _ = goal_env.reset(seed=seed, options={"level_seed": level_seed})
    other_env.reset(seed=seed, options={"level_seed": level_seed})
    driver = GoalDriver(model, other_env, seed)
    for _ in range(steps):
        np.testing.assert_allclose(driver.observation(), obs, atol=1e-5)
        action = model.act(obs)
        obs, _, terminated, truncated, _ = goal_env.step(action)
        other_env.step(action)
        if terminated or truncated:
            break
    return driver


def test_the_ego_seat_on_a_custom_map_matches_goal_env():
    model = goal_model(24)
    goal_env = GoalEnv(CustomSource(NARROW_GAP), EnvConfig())
    car_env = CarSceneEnv(FixedSceneSource(build_scene(NARROW_GAP)), junction_config())
    try:
        assert goal_env.observation_space.shape == (24,)
        drive_both(goal_env, car_env, model, 3, 0, 60)
    finally:
        goal_env.close()
        car_env.close()


def test_the_ego_and_a_bot_seat_at_the_junction_match_goal_env():
    model = goal_model(36)
    goal_env = GoalEnv(JunctionGoalSource(1), EnvConfig(), tracks=True)
    junction = JunctionEnv(1)
    try:
        driver = drive_both(goal_env, junction, model, 0, 40000, 40)
        # The bot seat's observation, taken from the ego's own seat, is the same layout and values.
        seat = _BotSeat(junction, EGO, tuple(junction.scene.ego.goal.position), junction._prev_action, True)
        np.testing.assert_allclose(GoalEnv._observation(seat), driver.observation(), atol=1e-5)
    finally:
        goal_env.close()
        junction.close()


def test_goal_problem_names_what_does_not_fit():
    junction = JunctionEnv(0)
    try:
        junction.reset(seed=0, options={"level_seed": 40000})
        assert goal_problem(goal_model(24).manifest, junction) is None
        assert goal_problem(goal_model(36).manifest, junction) is None
        assert "observes 30" in goal_problem(goal_model(30).manifest, junction)
        with pytest.raises(ModelError, match="does not fit"):
            GoalDriver(goal_model(30), junction, 0)
    finally:
        junction.close()


def test_registry_lists_goal_models_with_records_and_resolves_run_files(folders):
    models, runs = folders
    reg = ModelRegistry(models, runs_dir=runs)
    junction = JunctionEnv(0)
    try:
        junction.reset(seed=0, options={"level_seed": 40000})
        entries = {e["id"]: e for e in reg.entries(junction)}
        assert entries["npz:goal36"]["compatible"] and entries["npz:goal24"]["compatible"]
        assert entries["npz:goal36"]["record"] == {"map_name": "junction", "steps": 1234}
        assert "record" not in entries["npz:goal24"]
        assert not any(mid.startswith("run:") for mid in entries)
        for mid in (f"run:{RUN}/latest", f"run:{RUN}/00_untrained", "npz:goal36"):
            assert isinstance(reg.factory(mid)(junction, 0), GoalDriver), mid
    finally:
        junction.close()
    for bad in (f"run:{RUN}/01_final", "run:other/latest", "run:../runs/latest", f"run:{RUN}/../latest", "run:x/latest.npz"):
        with pytest.raises(ModelError, match="unknown id"):
            reg.factory(bad)
    with pytest.raises(ModelError, match="unknown id"):
        ModelRegistry(models).factory(f"run:{RUN}/latest")  # no runs folder


def test_registry_says_a_goal_model_does_not_drive_a_diffdrive(folders):
    models, runs = folders
    env = SimSession(build_scene({**NARROW_GAP})).env  # a car scene: fits
    reg = ModelRegistry(models, runs_dir=runs)
    try:
        assert {e["id"]: e for e in reg.entries(env)}["npz:goal24"]["compatible"]
    finally:
        env.close()
    from synthax.engine import generate_level
    from synthax.scene.convert import level_to_scene

    session = SimSession(level_to_scene(generate_level(0)))
    try:
        entry = {e["id"]: e for e in reg.entries(session.env)}["npz:goal24"]
        assert entry["compatible"] is False and "drives cars only" in entry["reason"]
    finally:
        session.close()


def test_a_junction_session_with_a_goal_ego_and_a_goal_bot(folders):
    models, runs = folders
    reg = ModelRegistry(models, runs_dir=runs)

    def resolve(name):
        return model_driver(reg.factory(name[len("model:"):]))

    spec = JunctionSpec(40000, 1, "left", ("model:npz:goal36",))
    session = SimSession(spec, driver=resolve(f"model:run:{RUN}/latest"), driver_name="goal", bot_driver=resolve)
    try:
        bot = next(a for a in session.env.actors if getattr(a, "driver", "") == "model:npz:goal36")
        assert isinstance(bot.policy, GoalDriver) and bot.policy.bot is bot
        start = session.env.world.pose(bot.id)
        assert session.step(100) > 0 and session.driver_error is None
        assert bot.error is None and (bot.finished or bot.status == "driving")
        moved = session.env.world.pose(bot.id)
        assert bot.finished or np.hypot(moved.x - start.x, moved.y - start.y) > 0.05
    finally:
        session.close()


def test_a_goal_model_drives_a_custom_map_on_the_server(folders):
    models, runs = folders
    live = Live(scenes_dir="scenes", models_dir=models, runs_dir=runs)
    try:
        status, view = live.call("POST", "/api/custom/load", {"document": NARROW_GAP, "driver": "model:npz:goal24"})
        assert status == 201, view
        status, out = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 50})
        assert status == 200 and out["frame"]["step"] > 0 and not out["frame"].get("driver_error")
        listed = live.call("GET", "/api/models?scene=" + view["scene_id"])[1]["models"]
        assert {m["id"]: m for m in listed}["npz:goal24"]["compatible"]
        status, view = live.call("POST", "/api/sessions", {"scene": "junction", "driver": f"model:run:{RUN}/latest"})
        assert status == 201, view
    finally:
        live.close()


def test_a_models_record_carries_what_it_was_trained_on(folders):
    models, _ = folders
    (models / "goal24.json").write_text(json.dumps(
        {"map": "custom_maps/m.json", "map_hash": "ab" * 32, "map_name": "m", "steps": 5, "run_dir": "x"}))
    (models / "goal36.json").write_text(json.dumps({"map": "junction", "map_hash": None, "map_name": "junction", "steps": 7}))
    junction = JunctionEnv(0)
    try:
        junction.reset(seed=0, options={"level_seed": 40000})
        entries = {e["id"]: e for e in ModelRegistry(models).entries(junction)}
    finally:
        junction.close()
    assert entries["npz:goal24"]["record"] == {"map": "custom_maps/m.json", "map_hash": "ab" * 32, "map_name": "m", "steps": 5}
    assert entries["npz:goal36"]["record"] == {"map": "junction", "map_hash": None, "map_name": "junction", "steps": 7}
