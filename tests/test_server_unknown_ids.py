"""Unknown session, job, run and model ids: a clean 404 with a short message, on every route that takes one."""

import sys
import time

import pytest
from server_helpers import Live

NO_ID = "0123456789abcdef"  # the shape of a session or job id that does not exist
SESSION, JOB = "<session>", "<job>"
JUNCTION = {"scene": "junction"}

# (method, path, body)
PATH_IDS = [
    ("GET", f"/api/sessions/{NO_ID}", None),
    ("DELETE", f"/api/sessions/{NO_ID}", None),
    ("GET", f"/api/sessions/{NO_ID}/frame", None),
    ("GET", f"/api/sessions/{NO_ID}/trace", None),
    ("GET", f"/api/sessions/{NO_ID}/stream", None),
    ("POST", f"/api/sessions/{NO_ID}/control", {"cmd": "pause"}),
    ("GET", f"/api/eval/{NO_ID}", None),
    ("POST", f"/api/eval/{NO_ID}/cancel", None),
    ("GET", f"/api/eval/{NO_ID}/episode?model=zero&seed=1", None),
    ("GET", "/api/sessions/not-an-id", None),
    ("GET", "/api/eval/not-an-id", None),
    ("GET", "/api/custom/saved?file=nope-0123abcd.json", None),
    ("POST", "/api/eval", {"models": ["zero"], "map": "nope-0123abcd.json"}),
    ("POST", "/api/train/start", {"map": "nope-0123abcd.json"}),
]
# A model or run id that is not there, in each place a route takes one.
MODEL_IDS = [
    ("POST", "/api/sessions", {**JUNCTION, "driver": "model:npz:nope"}),
    ("POST", "/api/sessions", {**JUNCTION, "driver": "model:run:nope/latest"}),
    ("POST", "/api/sessions", {**JUNCTION, "driver": "model:run:nope"}),
    ("POST", f"/api/sessions/{SESSION}/control", {"cmd": "driver", "name": "model:run:nope"}),
    ("POST", "/api/sessions", {"scene": "drone", "driver": "model:npz:nope"}),
    ("POST", f"/api/sessions/{SESSION}/control", {"cmd": "driver", "name": "model:npz:nope"}),
    ("POST", f"/api/sessions/{SESSION}/control", {"cmd": "driver", "name": "model:run:nope/00_final"}),
    ("POST", "/api/eval", {"models": ["npz:nope"]}),
    ("POST", "/api/eval", {"models": ["zero", "run:nope/latest"]}),
    ("GET", f"/api/eval/{JOB}/episode?model=npz:nope&seed=50000", None),
]


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    root = tmp_path_factory.mktemp("unknown_ids")
    (root / "models").mkdir()
    harmless = [sys.executable, "-c", "pass"]  # nothing may start a real training
    server = Live(models_dir=root / "models", custom_dir=root / "maps", runs_dir=root / "runs", allow_train=True,
                  train_command=harmless, goal_train_command=harmless)
    server.sid = server.call("POST", "/api/sessions", JUNCTION)[1]["id"]
    status, job = server.call("POST", "/api/eval", {"models": ["zero"], "scene": "junction", "episodes": 1, "traffic_level": 0})
    assert status == 202, job
    server.job = job["id"]
    yield server
    end = time.monotonic() + 60
    while server.call("GET", f"/api/eval/{server.job}")[1]["status"] == "running" and time.monotonic() < end:
        time.sleep(0.1)  # let the job finish: no thread is left running when the server goes
    server.close()


def ask(live, method, path, body):
    return live.call(method, path.replace(SESSION, live.sid).replace(JOB, live.job), body)


def ids(cases):
    return [f"{m} {p.split('?')[0][5:45]}" for m, p, _ in cases]


@pytest.mark.parametrize("method, path, body", PATH_IDS, ids=ids(PATH_IDS))
def test_an_unknown_session_job_or_map_is_a_404(live, method, path, body):
    status, reply = ask(live, method, path, body)
    assert status == 404 and 3 < len(reply["error"]) < 300


@pytest.mark.parametrize("method, path, body", MODEL_IDS, ids=ids(MODEL_IDS))
def test_an_unknown_model_or_run_is_a_404(live, method, path, body):
    status, reply = ask(live, method, path, body)
    assert status == 404 and "nope" in reply["error"] and len(reply["error"]) < 300
