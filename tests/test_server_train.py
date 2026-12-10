"""The optional training launcher (``synthax.server.training``), with fake commands."""

import json
import re
import sys
import time

import pytest
from server_helpers import Live

from synthax.server.evaljobs import JobError
from synthax.server.training import GOAL_CHECKPOINT_FREQ, MAX_ENVS, MAX_GOAL_TIMESTEPS, MAX_TIMESTEPS, goal_request, run_name, train_args
from test_goal_env import NARROW_GAP

FAKE = """import sys, time
print("args", " ".join(sys.argv[1:]), flush=True)
for i in range(600):
    print("step", i, flush=True)
    time.sleep(0.05)
"""


# A stand-in for scripts/train_goal.py: progress lines until its STOP file appears, then an index.
FAKE_GOAL = """import json, pathlib, sys, time
args = sys.argv[1:]
print("args", " ".join(args), flush=True)
out = pathlib.Path(args[args.index("--out") + 1])
out.mkdir(parents=True)
for i in range(1, 600):
    if (out / "STOP").exists():
        (out / "STOP").unlink()
        print("STOP file found", flush=True)
        break
    with open(out / "progress.jsonl", "a") as f:
        f.write(json.dumps({"step": 4096 * i, "wall_seconds": 0.05 * i, "stage": "a" if i < 4 else "b", "stage_success": 0.5,
                            "episodes": i, "success": 0.4, "collision": 0.5, "timeout": 0.1, "mean_return": 0.0}) + "\\n")
    time.sleep(0.05)
(out / "milestones").mkdir()
(out / "milestones" / "00_untrained.npz").write_bytes(b"")
(out / "milestones.json").write_text(json.dumps([
    {"index": 0, "label": "untrained", "file": "00_untrained.npz", "step": 0, "stage": "a", "stage_success": None},
    {"index": 1, "label": "bad", "file": "../evil.npz", "step": 1, "stage": "a", "stage_success": None}]))
"""


@pytest.fixture
def live(tmp_path):
    fake, fake_goal = tmp_path / "fake_train.py", tmp_path / "fake_goal.py"
    fake.write_text(FAKE)
    fake_goal.write_text(FAKE_GOAL)
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", allow_train=True, train_command=[sys.executable, str(fake)],
                  goal_train_command=[sys.executable, str(fake_goal)], custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    yield server
    server.close()


def status_until(live, predicate, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        view = live.call("GET", "/api/train/status")[1]
        if predicate(view):
            return view
        time.sleep(0.05)
    raise AssertionError(view)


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
        assert server.call("POST", "/api/train/start", {"junction": True})[0] == 403
        for path in ("status", "progress", "milestones"):
            assert server.call("GET", "/api/train/" + path)[0] == 403
    finally:
        server.close()


def test_goal_requests_are_whitelisted():
    assert goal_request({"junction": True}) == {"map": None, "total_timesteps": 800_000, "n_envs": 4, "seed": 0}
    assert goal_request({"map": "narrow-gap-714a20d3.json", "total_timesteps": 10_000, "n_envs": MAX_ENVS, "seed": 9}) == {
        "map": "narrow-gap-714a20d3.json", "total_timesteps": 10_000, "n_envs": MAX_ENVS, "seed": 9}
    assert re.fullmatch(r"app-narrow-gap-\d{8}-\d{6}", run_name("narrow-gap-714a20d3.json"))
    assert re.fullmatch(r"app-junction-\d{8}-\d{6}", run_name(None))
    assert len(run_name("a" * 51 + "-0123abcd.json")) <= 40


@pytest.mark.parametrize(
    "body, needle",
    [
        ({}, "map"),
        ({"junction": False}, "map"),
        ({"junction": 1}, "map"),
        ({"map": "x-0123abcd.json", "junction": True}, "map"),
        ({"map": "../custom_maps/x.json"}, "map"),
        ({"map": "C:/x.json"}, "map"),
        ({"map": "--resume"}, "map"),
        ({"junction": True, "total_timesteps": MAX_GOAL_TIMESTEPS + 1}, "total_timesteps"),
        ({"junction": True, "total_timesteps": 100}, "total_timesteps"),
        ({"junction": True, "n_envs": 0}, "n_envs"),
        ({"junction": True, "n_envs": True}, "n_envs"),
        ({"junction": True, "seed": -1}, "seed"),
        ({"junction": True, "flags": "--resume"}, "flags"),
        (["--junction"], "JSON object"),
    ],
)
def test_bad_goal_requests(body, needle):
    with pytest.raises(JobError, match=needle):
        goal_request(body)


def test_goal_run_start_progress_refusals_stop_and_milestones(live, tmp_path):
    status, saved = live.call("POST", "/api/custom/saved", NARROW_GAP)
    assert status == 201
    assert live.call("POST", "/api/train/start", {"map": "missing-0123abcd.json"})[0] == 404
    assert live.call("POST", "/api/train/start", {"map": saved["file"], "n_envs": 99})[0] == 400
    assert live.call("GET", "/api/train/progress")[1] == {"run": None}
    assert live.call("GET", "/api/train/milestones")[1] == {"run": None, "milestones": [], "latest": None}

    status, view = live.call("POST", "/api/train/start", {"map": saved["file"], "total_timesteps": 20_000, "n_envs": 2, "seed": 5})
    assert status == 202 and view["running"] and view["kind"] == "goal" and view["map_name"] == "Narrow gap"
    run = view["run"]
    assert re.fullmatch(r"app-narrow-gap-\d{8}-\d{6}", run)
    view = status_until(live, lambda v: v["lines"])
    run_dir = tmp_path / "runs" / run
    assert view["lines"][0] == (f"args --map {tmp_path / 'maps' / saved['file']} --out {run_dir} --total-timesteps 20000 "
                                f"--n-envs 2 --seed 5 --checkpoint-freq {GOAL_CHECKPOINT_FREQ}")

    # One run at a time, and none beside an evaluation job.
    status, body = live.call("POST", "/api/train/start", {"junction": True})
    assert status == 409 and "already running" in body["error"]
    assert live.call("POST", "/api/train", {"run_name": "x"})[0] == 409
    status, body = live.call("POST", "/api/eval", {"models": ["oracle"], "episodes": 1})
    assert status == 409 and "training" in body["error"]

    end = time.monotonic() + 20
    while (progress := live.call("GET", "/api/train/progress")[1])["step"] < 4096 * 5 and time.monotonic() < end:
        time.sleep(0.05)
    assert progress["run"] == run and progress["running"] and progress["kind"] == "custom"
    assert progress["total_steps"] == 20_000 and progress["stage"] == "b" and progress["stage_count"] == 6
    assert progress["stage_text"] == "Learning to reach the goal on an empty road" and progress["series"]
    assert [c["stage"] for c in progress["stage_changes"]] == ["a", "b"] and progress["steps_per_second"] > 0

    status, view = live.call("POST", "/api/train/stop")
    assert status == 200 and view["stopping"] and view["running"]
    view = status_until(live, lambda v: not v["running"])
    assert view["returncode"] == 0 and "STOP file found" in view["lines"] and not view["stopping"]
    assert not (run_dir / "STOP").exists()

    out = live.call("GET", "/api/train/milestones")[1]
    assert out["run"] == run and out["kind"] == "custom" and out["map"] == saved["file"] and out["seed"] == 50000
    assert out["latest"] is None and out["params"] is None and out["scene"].startswith("upload:")
    assert out["milestones"] == [{"label": "untrained", "step": 0, "stage": "a", "stage_success": None,
                                  "model": f"run:{run}/00_untrained"}]
    assert any(s["id"] == out["scene"] for s in live.call("GET", "/api/scenes")[1]["scenes"])
    assert live.call("GET", "/api/train/progress")[1]["running"] is False
    for path in ("/api/train/start", "/api/train/stop"):
        assert live.call("GET", path)[0] == 405
    for path in ("/api/train/status", "/api/train/progress", "/api/train/milestones"):
        assert live.call("POST", path, {})[0] == 405


def test_a_junction_goal_run_watches_light_traffic(live):
    status, view = live.call("POST", "/api/train/start", {"junction": True})
    assert status == 202 and view["map_name"] == "junction" and view["run"].startswith("app-junction-")
    view = status_until(live, lambda v: v["lines"])
    assert view["lines"][0].startswith("args --junction --out ") and "--total-timesteps 800000 --n-envs 4 --seed 0" in view["lines"][0]
    out = live.call("GET", "/api/train/milestones")[1]
    assert out["scene"] == "junction" and out["params"] == {"seed": 50000, "traffic_level": 1} and out["kind"] == "junction"
    live.call("POST", "/api/train/stop")
    status_until(live, lambda v: not v["running"])


def test_a_new_run_never_takes_the_folder_of_a_finished_one(live, tmp_path):
    # Two starts in the same second would share a name; here the folders of this second and the next few are taken.
    now = time.time()
    taken = [run_name(None, now + k) for k in range(-1, 4)]
    for name in taken:
        (tmp_path / "runs" / name).mkdir(parents=True)
        (tmp_path / "runs" / name / "latest.npz").write_bytes(b"finished")
    status, view = live.call("POST", "/api/train/start", {"junction": True})
    assert status == 202 and view["run"] not in taken and re.fullmatch(r"app-junction-\d{8}-\d{6}", view["run"])
    status_until(live, lambda v: v["lines"])
    live.call("POST", "/api/train/stop")
    status_until(live, lambda v: not v["running"])
    assert [(tmp_path / "runs" / name / "latest.npz").read_bytes() for name in taken] == [b"finished"] * len(taken)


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
