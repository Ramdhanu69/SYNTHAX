import time

import pytest
from server_helpers import Live

from synthax.server.evaljobs import JobError, JobSpec, make_job_env


@pytest.fixture
def live(tmp_path):
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    yield server
    server.close()


def finished(live, job, timeout=50):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        view = live.call("GET", f"/api/eval/{job['id']}")[1]
        if view["status"] != "running":
            return view
        time.sleep(0.1)
    raise AssertionError(view)


@pytest.mark.parametrize(
    "spec, needle",
    [(JobSpec(("autopilot",), "drone:lake"), "no drone scene"), (JobSpec(("autopilot",), "drone:tunnel", world="R"), "world")],
)
def test_bad_drone_jobs(spec, needle):
    with pytest.raises(JobError, match=needle):
        make_job_env(spec, None)


def test_the_autopilot_against_random_on_a_drone_scene(live):
    status, job = live.call("POST", "/api/eval", {"models": ["autopilot", "random"], "scene": "drone:field_easy", "episodes": 2, "seed_start": 60000})
    assert status == 202, job
    view = finished(live, job)
    assert view["status"] == "done", view["error"]
    auto, rand = view["results"]["autopilot"], view["results"]["random"]
    assert auto["successes"] == 2 and auto["min_clearance"] > 0.15
    assert rand["successes"] == 0 and rand["collision_rate"] + rand["timeout_rate"] == 1
    assert view["comparisons"][0]["seeds"] == 2

    row = view["episodes"]["autopilot"][0]
    status, ep = live.call("GET", f"/api/eval/{job['id']}/episode?model=autopilot&seed=60000")
    assert status == 200
    assert {k: ep[k] for k in row} == row
    assert len(ep["trace"]["frames"]) == row["steps"] + 1 and ep["scene"]["drone"]["kind"] == "field"


def test_the_autopilot_flies_drones_only(live):
    status, body = live.call("POST", "/api/eval", {"models": ["autopilot"], "episodes": 1})
    assert status == 400 and "flies drones only" in body["error"]
