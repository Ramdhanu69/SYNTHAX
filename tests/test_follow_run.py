"""model:run:<run>: a session that follows a training run loads the run's newest latest.npz at every reset."""

import os

import numpy as np
import pytest
from server_helpers import Live
from test_goal_seat import RUN, goal_model

from synthax.models.adapter import UnknownModelError
from synthax.models.registry import ModelRegistry
from synthax.server.drivers import Followed, driver_status, follow_run_driver
from synthax.server.session import JunctionSpec, SimSession

T0 = 1_700_000_000_000_000_000  # ns, an arbitrary start for the files' times
SPEC = JunctionSpec(level_seed=40000, traffic_level=0)
SESSION = {"scene": "junction", "seed": 40000, "params": {"seed": 40000, "traffic_level": 0}}


def save_checkpoint(runs, steps, model, t):
    """What train_goal.py does at a checkpoint: the zip first, then latest.npz (a moment later)."""
    zip_path = runs / RUN / "checkpoints" / f"model_{steps}_steps.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    zip_path.write_bytes(b"never loaded")
    os.utime(zip_path, ns=(t, t))
    model.save(runs / RUN / "latest.npz")
    os.utime(runs / RUN / "latest.npz", ns=(t + 1000, t + 1000))


def weights(policy):
    return policy.model.layers[0][0]


def test_the_newest_model_is_loaded_at_every_reset(tmp_path):
    runs = tmp_path / "runs"
    save_checkpoint(runs, 1000, goal_model(36, 2), T0)
    reg = ModelRegistry(tmp_path / "models", runs_dir=runs)
    session = SimSession(SPEC, driver=follow_run_driver(reg, RUN), driver_name=f"model:run:{RUN}")
    try:
        first = session.policy
        assert isinstance(first, Followed) and driver_status(first, {}) == "model after 1,000 steps"
        assert np.array_equal(weights(first), goal_model(36, 2).layers[0][0])

        save_checkpoint(runs, 2000, goal_model(36, 5), T0 + 10**9)  # training moved on
        session.step(5)
        assert session.policy is first, "the model stays the same during an attempt"
        session.reset()
        assert session.policy is not first and driver_status(session.policy, {}) == "model after 2,000 steps"
        assert np.array_equal(weights(session.policy), goal_model(36, 5).layers[0][0])

        save_checkpoint(runs, 3000, goal_model(36, 7), T0 + 2 * 10**9)
        session.set_source(JunctionSpec(level_seed=40001, traffic_level=0))  # the next seed, as Keep trying asks
        assert driver_status(session.policy, {}) == "model after 3,000 steps"
        assert np.array_equal(weights(session.policy), goal_model(36, 7).layers[0][0])
    finally:
        session.close()


def test_the_checkpoint_is_the_newest_zip_not_written_after_latest(tmp_path):
    runs = tmp_path / "runs"
    save_checkpoint(runs, 1000, goal_model(36, 2), T0)
    reg = ModelRegistry(tmp_path / "models", runs_dir=runs)
    late = runs / RUN / "checkpoints" / "model_2000_steps.zip"  # a checkpoint whose latest.npz is not written yet
    late.write_bytes(b"x")
    os.utime(late, ns=(T0 + 5000, T0 + 5000))
    assert reg.latest(RUN)[1] == 1000
    (runs / RUN / "checkpoints" / "model_vecnormalize_9000_steps.pkl").write_bytes(b"x")  # not a model zip
    assert reg.latest(RUN)[1] == 1000
    for p in (runs / RUN / "checkpoints").iterdir():
        p.unlink()
    assert reg.latest(RUN)[1] is None
    assert driver_status(Followed(object(), None), {}) == "newest model of the run"


@pytest.mark.parametrize("run", ["nope", "..", "../runs", "a/b", "", "x" * 41, "run:nope", f"{RUN}/latest", f"{RUN}.npz"])
def test_a_bad_run_id_is_refused(tmp_path, run):
    save_checkpoint(tmp_path / "runs", 1000, goal_model(36, 2), T0)
    reg = ModelRegistry(tmp_path / "models", runs_dir=tmp_path / "runs")
    with pytest.raises(UnknownModelError, match="There is no training run called"):
        follow_run_driver(reg, run)
    with pytest.raises(UnknownModelError, match="There is no training run called"):
        ModelRegistry(tmp_path / "models").latest(RUN)  # no runs folder at all


def test_a_run_without_latest_npz_is_reported_in_plain_words(tmp_path):
    runs = tmp_path / "runs"
    (runs / RUN / "milestones").mkdir(parents=True)
    goal_model(36, 3).save(runs / RUN / "milestones" / "00_untrained.npz")  # only latest.npz is ever used
    (runs / RUN / "best_model.zip").write_bytes(b"x")
    (runs / RUN / "latest.npz.bak").write_bytes(b"x")
    reg = ModelRegistry(tmp_path / "models", runs_dir=runs)
    with pytest.raises(UnknownModelError, match=f"The run '{RUN}' has not saved a model yet. Try again in a minute."):
        follow_run_driver(reg, RUN)


def test_the_api_follows_a_run_and_refuses_what_it_cannot(tmp_path):
    runs = tmp_path / "runs"
    (runs / "app-empty-20261206-130000").mkdir(parents=True)
    save_checkpoint(runs, 1000, goal_model(36, 2), T0)
    live = Live(models_dir=tmp_path / "models", runs_dir=runs)
    try:
        status, view = live.call("POST", "/api/sessions", {**SESSION, "driver": f"model:run:{RUN}"})
        assert status < 300 and view["frame"]["driver"] == f"model:run:{RUN}"
        assert view["frame"]["driver_status"] == "model after 1,000 steps"
        save_checkpoint(runs, 2000, goal_model(36, 5), T0 + 10**9)
        status, out = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "reset"})
        assert status == 200 and out["frame"]["driver_status"] == "model after 2,000 steps"

        for bad, words in [("model:run:nope", "no training run called 'nope'"), ("model:run:..", "no training run"),
                           ("model:run:../runs", "unknown id"),
                           ("model:run:app-empty-20261206-130000", "has not saved a model yet")]:
            status, body = live.call("POST", "/api/sessions", {**SESSION, "driver": bad})
            assert status == 404 and words in body["error"], bad
            status, body = live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "driver", "name": bad})
            assert status == 404 and words in body["error"], bad
    finally:
        live.close()
