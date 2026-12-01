"""The optional training launcher (``synthax.server.training``), with a fake command."""

import sys
import time

import pytest
from server_helpers import Live

from synthax.server.evaljobs import JobError
from synthax.server.training import MAX_TIMESTEPS, train_args

FAKE = """import sys, time
print("args", " ".join(sys.argv[1:]), flush=True)
for i in range(600):
    print("step", i, flush=True)
    time.sleep(0.05)
"""


@pytest.fixture
def live(tmp_path):
    fake = tmp_path / "fake_train.py"
    fake.write_text(FAKE)
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", allow_train=True, train_command=[sys.executable, str(fake)])
    yield server
    server.close()


def log_until(live, predicate, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        view = live.call("GET", "/api/train/log")[1]
        if predicate(view):
            return view
        time.sleep(0.05)
    raise AssertionError(view)


def test_arguments_are_fixed_flags_only():
    assert train_args({"run_name": "car_b-1"}) == [
        "--run-name", "car_b-1", "--total-timesteps", "200000", "--seed", "0", "--randomization", "off", "--traffic-levels", "0,1,2"]
    assert train_args({"run_name": "x", "total_timesteps": 5000, "seed": 3, "randomization": "on", "traffic_levels": [3, 1]})[-4:] == [
        "--randomization", "on", "--traffic-levels", "3,1"]


@pytest.mark.parametrize(
    "body, needle",
    [
        ({}, "run_name"),
        ({"run_name": "../evil"}, "run_name"),
        ({"run_name": "a b"}, "run_name"),
        ({"run_name": "--resume"}, "run_name"),  # would read as a flag
        ({"run_name": "x", "total_timesteps": MAX_TIMESTEPS + 1}, "total_timesteps"),
        ({"run_name": "x", "total_timesteps": 10}, "total_timesteps"),
        ({"run_name": "x", "seed": -1}, "seed"),
        ({"run_name": "x", "randomization": "maybe"}, "randomization"),
        ({"run_name": "x", "traffic_levels": [1, 1]}, "traffic_levels"),
        ({"run_name": "x", "traffic_levels": [4]}, "traffic_levels"),
        ({"run_name": "x", "traffic_levels": [True]}, "traffic_levels"),
        ({"run_name": "x", "extra_args": "--resume"}, "extra_args"),
        ("--run-name x", "JSON object"),
    ],
)
def test_bad_requests(body, needle):
    with pytest.raises(JobError, match=needle):
        train_args(body)


def test_off_by_default(tmp_path):
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "m")
    try:
        assert server.call("POST", "/api/train", {"run_name": "x"})[0] == 403
        assert server.call("GET", "/api/train/log")[0] == 403
        assert server.call("POST", "/api/train/stop")[0] == 403
    finally:
        server.close()


def test_start_log_refusals_and_stop(live):
    status, view = live.call("POST", "/api/train", {"run_name": "smoke", "total_timesteps": 2048})
    assert status == 202 and view["running"]
    view = log_until(live, lambda v: len(v["lines"]) >= 3)
    assert view["lines"][0] == "args --run-name smoke --total-timesteps 2048 --seed 0 --randomization off --traffic-levels 0,1,2"
    status, body = live.call("POST", "/api/train", {"run_name": "again"})
    assert status == 409 and "already running" in body["error"]
    status, body = live.call("POST", "/api/eval", {"models": ["oracle"], "episodes": 1})
    assert status == 409 and "training" in body["error"]
    status, view = live.call("POST", "/api/train/stop")
    assert status == 200 and not view["running"] and view["returncode"] is not None
    assert live.call("GET", "/api/train/log")[1]["args"][1] == "smoke"
    assert live.call("GET", "/api/train")[0] == 405 and live.call("POST", "/api/train/log")[0] == 405


def test_no_training_while_a_job_runs(live):
    status, job = live.call("POST", "/api/eval", {"models": ["zero"], "traffic_level": 0, "episodes": 40})
    assert status == 202
    status, body = live.call("POST", "/api/train", {"run_name": "x"})
    assert status == 409 and "evaluation job" in body["error"]
    live.call("POST", f"/api/eval/{job['id']}/cancel")
