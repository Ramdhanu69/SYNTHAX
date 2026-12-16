"""Watching a drone training run: ``model:run:<run>`` drone sessions that load the run's model at every reset,
in the world of the phase the run is in, with a fake run folder."""

import json
import sys
import time

import pytest
from server_helpers import Live
from test_server_drone import mlp_bytes

from synthax.drone.env import OBS_SIZE
from synthax.models.registry import ModelRegistry
from synthax.server.drone_session import WAITING, DroneSession, drone_driver, drone_frame, drone_spec

RUN = "app-drone-20261216-120000"


def progress(run_dir, stage):
    with open(run_dir / "progress.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"step": 4096, "stage": stage}) + "\n")


@pytest.fixture
def run_dir(tmp_path):
    d = tmp_path / "runs" / RUN
    (d / "milestones").mkdir(parents=True)
    return d


def session(tmp_path, name=f"model:run:{RUN}", pending=None):
    registry = ModelRegistry(tmp_path / "models", runs_dir=tmp_path / "runs")
    return DroneSession(drone_spec({}), driver=drone_driver(name, registry, pending), driver_name=name)


def test_nothing_flies_before_the_first_checkpoint_and_it_is_taken_when_it_appears(tmp_path, run_dir):
    s = session(tmp_path)
    try:
        s.play(now=0.0)
        frame = drone_frame(s)
        assert frame["waiting"] and frame["driver_status"] == WAITING and frame["stage"] == "a"
        assert s.step(30) == 0 and s.advance(now=100.0) == 0 and s.steps == 0 and s.running
        (run_dir / "latest.npz").write_bytes(mlp_bytes(OBS_SIZE, 4))
        time.sleep(0.6)  # the next look
        assert s.advance(now=101.0) == 0 and not drone_frame(s)["waiting"] and s.running
        assert s.advance(now=102.0) == 30, "it flies from the moment it has a model, not from when it started waiting"
    finally:
        s.close()


def test_the_world_follows_the_runs_phase_at_the_next_attempt(tmp_path, run_dir):
    (run_dir / "latest.npz").write_bytes(mlp_bytes(OBS_SIZE, 4))
    progress(run_dir, "a")
    s = session(tmp_path)
    try:
        frame = drone_frame(s)
        assert frame["stage"] == "a" and frame["boxes"] == [] and frame["hud"]["goal_distance"] < 3.0
        progress(run_dir, "d3")
        s.step(5)
        assert drone_frame(s)["boxes"] == [], "the world does not change during an attempt"
        s.reset(seed=1)
        frame = drone_frame(s)
        assert frame["stage"] == "d3" and frame["boxes"] and frame["hud"]["goal_distance"] > 10.0
        progress(run_dir, "f")
        s.reset()
        assert any(b["kind"] == "tunnel" for b in drone_frame(s)["boxes"])
        # Another pilot gets the scene that was picked again.
        registry = s.driver.registry
        s.set_driver(drone_driver("autopilot", registry), "autopilot")
        s.reset()
        frame = drone_frame(s)
        assert frame["stage"] is None and not any(b["kind"] == "tunnel" for b in frame["boxes"])
    finally:
        s.close()


@pytest.mark.parametrize("label, stage", [("00_untrained", "a"), ("02_stage_c", "c"), ("06_final", "d2")])
def test_a_milestone_flies_in_its_phases_world(tmp_path, run_dir, label, stage):
    (run_dir / "milestones" / f"{label}.npz").write_bytes(mlp_bytes(OBS_SIZE, 4))
    progress(run_dir, "d2")
    s = session(tmp_path, f"model:run:{RUN}/{label}")
    try:
        frame = drone_frame(s)
        assert frame["stage"] == stage and not frame["waiting"]
        s.step(3)
        assert s.steps == 3 and s.driver_error is None
    finally:
        s.close()


@pytest.mark.parametrize("name", [
    "model:run:nope", "model:run:..", "model:run:../runs", "model:run:", f"model:run:{RUN}/latest.npz",
    f"model:run:{RUN}/99_stage_b", f"model:run:{RUN}/../latest", f"model:run:{RUN}/best_model", "model:run:" + "x" * 41,
])
def test_a_bad_run_or_milestone_is_refused(tmp_path, run_dir, name):
    (run_dir / "best_model.zip").write_bytes(b"x")
    live = Live(models_dir=tmp_path / "models", runs_dir=tmp_path / "runs")
    try:
        status, out = live.call("POST", "/api/sessions", {"scene": "drone", "driver": name})
        assert status == 404, out
    finally:
        live.close()


def test_only_latest_npz_is_read_and_a_car_model_stops_with_its_reason(tmp_path, run_dir):
    (run_dir / "model.zip").write_bytes(b"never loaded")  # a pickle: waiting, not loaded
    (run_dir / "latest.pkl").write_bytes(b"never loaded")
    s = session(tmp_path)
    try:
        assert drone_frame(s)["waiting"]
        (run_dir / "latest.npz").write_bytes(mlp_bytes(24, 2, env_id="Synthax-Goal-v0"))
        s.reset()
        assert s.step(1) == 0 and "drives cars only" in s.driver_error and not s.running
    finally:
        s.close()


def test_a_practising_model_flies_with_its_own_exploration_and_a_finished_one_without(tmp_path, run_dir):
    """The zero network alone only hovers on the floor; with its saved noise it takes off, as in training."""
    (run_dir / "latest.npz").write_bytes(mlp_bytes(OBS_SIZE, 4, action_std=[1.0] * 4))
    s = session(tmp_path)
    try:
        def flight(seed):
            s.reset(seed=seed)
            s.step(60)
            return drone_frame(s)["drone"]["position"]

        first = flight(3)
        assert s.driver_error is None and abs(first[0] - 0.0) > 1e-3
        assert flight(3) == first, "the same attempt flies the same way again"
        assert flight(4) != first
        noisy = drone_frame(s)["drone"]["action"]
        assert any(abs(a) > 0.05 for a in noisy) and all(-1.0 <= a <= 1.0 for a in noisy)
        (run_dir / "latest.npz").write_bytes(mlp_bytes(OBS_SIZE, 4))  # the run has finished
        s.reset(seed=3)
        s.step(60)
        assert all(abs(a) < 1e-6 for a in drone_frame(s)["drone"]["action"])
    finally:
        s.close()


def test_the_server_watches_the_run_it_just_started_and_lists_its_milestones(tmp_path):
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    live = Live(models_dir=tmp_path / "models", runs_dir=tmp_path / "runs", allow_train=True, drone_train_command=sleeper)
    try:
        assert live.call("POST", "/api/train/drone/start", {})[0] == 202
        run = live.call("GET", "/api/train/drone/progress")[1]["run"]
        status, view = live.call("POST", "/api/sessions", {"scene": "drone", "driver": f"model:run:{run}"})
        assert status == 201 and view["frame"]["waiting"] and view["frame"]["driver_status"] == WAITING
        folder = tmp_path / "runs" / run
        folder.mkdir(parents=True)
        entries = [{"index": 0, "label": "untrained", "file": "00_untrained.npz", "step": 0, "stage": "a"},
                   {"index": 1, "label": "bad", "file": "../evil.npz", "step": 1, "stage": "a"}]
        (folder / "milestones.json").write_text(json.dumps(entries))
        out = live.call("GET", "/api/train/drone/progress")[1]
        assert out["milestones"] == [{"label": "untrained", "step": 0, "stage": "a", "stage_success": None,
                                      "model": f"run:{run}/00_untrained"}]
    finally:
        live.close()
