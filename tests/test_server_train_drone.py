"""Drone runs of the training launcher (``scripts/train_drone.py`` from the app), with a fake command."""

import json
import re
import sys
import time

import pytest
from server_helpers import Live
from test_server_train import status_until

from synthax.server.evaljobs import JobError
from synthax.server.training import DRONE_TIMESTEPS, MAX_GOAL_TIMESTEPS, TrainLauncher, drone_request

# A stand-in for scripts/train_drone.py: progress lines until its STOP file appears, then the export.
FAKE_DRONE = """import json, pathlib, sys, time
args = sys.argv[1:]
print("args", " ".join(args), flush=True)
out = pathlib.Path(args[args.index("--out") + 1])
models = pathlib.Path(args[args.index("--models-dir") + 1])
out.mkdir(parents=True)
for i in range(1, 600):
    if (out / "STOP").exists():
        (out / "STOP").unlink()
        print("STOP file found", flush=True)
        break
    with open(out / "progress.jsonl", "a") as f:
        f.write(json.dumps({"step": 4096 * i, "wall_seconds": 0.05 * i, "stage": "a" if i < 4 else "d1",
                            "stage_success": 0.25, "episodes": 10 * i, "success": 0.2, "collision": 0.5, "timeout": 0.3,
                            "mean_return": 0.0}) + "\\n")
    time.sleep(0.05)
models.mkdir(parents=True, exist_ok=True)
(models / (out.name + ".npz")).write_bytes(b"model")
(models / (out.name + ".json")).write_text(json.dumps({"env_id": "Synthax-Drone-v0", "stage": "d1"}))
"""


@pytest.fixture
def live(tmp_path):
    fake = tmp_path / "fake_drone.py"
    fake.write_text(FAKE_DRONE)
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", allow_train=True, train_command=sleeper,
                  goal_train_command=sleeper, drone_train_command=[sys.executable, str(fake)],
                  custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    yield server
    server.close()


def test_drone_requests_are_whitelisted():
    assert drone_request({}) == {"total_timesteps": DRONE_TIMESTEPS, "seed": 0}
    assert drone_request({"total_timesteps": 5_500_000, "seed": 3}) == {"total_timesteps": 5_500_000, "seed": 3}


@pytest.mark.parametrize(
    "body, needle",
    [
        ({"total_timesteps": MAX_GOAL_TIMESTEPS + 1}, "total_timesteps"),
        ({"total_timesteps": 100}, "total_timesteps"),
        ({"total_timesteps": True}, "total_timesteps"),
        ({"seed": -1}, "seed"),
        ({"out": "C:/elsewhere"}, "out"),
        ({"resume": True}, "resume"),
        (["--resume"], "JSON object"),
    ],
)
def test_bad_drone_requests(body, needle):
    with pytest.raises(JobError, match=needle):
        drone_request(body)


def test_drone_run_start_progress_busy_stop_and_model(live, tmp_path):
    assert live.call("GET", "/api/train/drone/progress")[1] == {"run": None}
    status, view = live.call("POST", "/api/train/drone/start", {"total_timesteps": 20_000, "seed": 4})
    assert status == 202 and view["running"] and view["kind"] == "drone"
    view = status_until(live, lambda v: v["lines"])
    run = next(p.name for p in (tmp_path / "runs").iterdir())
    assert re.fullmatch(r"app-drone-\d{8}-\d{6}", run)
    assert view["lines"][0] == (f"args --out {tmp_path / 'runs' / run} --total-timesteps 20000 --seed 4 "
                                f"--models-dir {tmp_path / 'models'}")
    # The car's status and progress do not take the drone run as theirs.
    assert view["run"] is None and view["map_name"] is None
    assert live.call("GET", "/api/train/progress")[1] == {"run": None}

    # One run at a time, car or drone, and none beside an evaluation job.
    for path, body in (("/api/train/drone/start", {}), ("/api/train/start", {"junction": True}), ("/api/train", {"run_name": "x"})):
        status, out = live.call("POST", path, body)
        assert status == 409 and "already running" in out["error"], path
    status, out = live.call("POST", "/api/eval", {"models": ["oracle"], "episodes": 1})
    assert status == 409 and "training" in out["error"]

    end = time.monotonic() + 20
    while (p := live.call("GET", "/api/train/drone/progress")[1]).get("stage") != "d1" and time.monotonic() < end:
        time.sleep(0.05)
    assert p["run"] == run and p["running"] and not p["stopping"] and p["returncode"] is None
    assert p["phases"] == ["a", "b", "c", "d1", "d2", "d3", "e", "f"]
    assert p["stage_number"] == 4 and p["stage_success"] == 0.25 and p["episodes"] > 0 and p["total_steps"] == 20_000
    assert p["eta_seconds"] is not None and p["model"] is None and p["reached"] is None

    status, view = live.call("POST", "/api/train/stop")
    assert status == 200 and view["running"] and view["stopping"]
    assert live.call("GET", "/api/train/drone/progress")[1]["stopping"]
    view = status_until(live, lambda v: not v["running"])
    assert view["returncode"] == 0 and "STOP file found" in view["lines"]
    p = live.call("GET", "/api/train/drone/progress")[1]
    assert not p["running"] and p["returncode"] == 0 and p["model"] == f"npz:{run}" and p["reached"] == "d1"
    assert json.loads((tmp_path / "models" / f"{run}.json").read_text())["stage"] == "d1"

    assert live.call("GET", "/api/train/drone/start")[0] == 405
    assert live.call("POST", "/api/train/drone/progress", {})[0] == 405


def test_a_car_run_after_a_drone_run_does_not_report_as_drone(live):
    live.call("POST", "/api/train/drone/start", {})
    status_until(live, lambda v: v["lines"])
    live.call("POST", "/api/train/stop")
    status_until(live, lambda v: not v["running"])
    assert live.call("POST", "/api/train", {"run_name": "car"})[0] == 202
    p = live.call("GET", "/api/train/drone/progress")[1]
    assert not p["running"] and p["returncode"] is None
    view = live.call("POST", "/api/train/stop")[1]  # a junction run is still stopped at once
    assert not view["running"] and view["kind"] == "junction"


def test_stop_while_a_drone_run_starts_up_ends_it_now(tmp_path):
    launcher = TrainLauncher(drone_command=[sys.executable, "-c", "import time; time.sleep(60)"])
    view = launcher.start_drone({}, lambda: False, tmp_path / "runs", tmp_path / "models")
    assert view["running"] and view["kind"] == "drone"
    view = launcher.request_stop()  # no run folder yet: nothing to save
    assert not view["running"] and not view["stopping"] and not (tmp_path / "runs").exists()


def test_off_by_default(tmp_path):
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "m")
    try:
        # No body: the 403 comes before the body is read, and an unread body can abort the connection on Windows.
        assert server.call("POST", "/api/train/drone/start")[0] == 403
        assert server.call("GET", "/api/train/drone/progress")[0] == 403
    finally:
        server.close()
