"""End-to-end check of training from the app: ``python scripts/train_check.py``.

Runs the app's server on a free port in a temporary folder, with a fake training command in
place of ``scripts/train_goal.py``: the fake writes progress lines, a ``latest.npz``, milestone
models (untrained, stage_b, final) and ``milestones.json`` the way the real trainer does, and
stops at the STOP file. Through the HTTP API the check saves a map, starts a training run,
polls its progress and milestones, stops it, loads the final milestone into a session and
drives it 100 steps. Exits 0 when everything holds, else 1.
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from synthax.server.http_server import SimServer, serve_in_thread

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = {
    "name": "train check",
    "size": [8, 5],
    "obstacles": [{"kind": "box", "x": 4, "y": 3.2, "w": 1, "h": 1, "yaw": 0}],
    "start": [1, 2, 0],
    "goal": [7, 2],
}
DRIVE_STEPS, CHUNK = 100, 25
TIMEOUT = 30.0  # s to wait for each state of the fake run

# The fake trainer: tiny goal-only models of the observation a custom map gives (24 numbers).
FAKE_TRAINER = """import json, os, pathlib, sys, time
import numpy as np
from synthax.models.numpy_mlp import NumpyMLP

args = sys.argv[1:]
out = pathlib.Path(args[args.index("--out") + 1])
(out / "milestones").mkdir(parents=True)
rng = np.random.default_rng(0)
entries = []

def model(name):
    manifest = {"name": name, "env_id": "Synthax-Goal-v0", "source": "train_check", "obs_dim": 24, "action_dim": 2,
                "action_low": [-1.0, -1.0], "action_high": [1.0, 1.0], "obs_norm": None, "created": "2026-01-01T00:00:00"}
    layers = [(rng.normal(0, 0.3, (24, 8)), np.zeros(8)), (rng.normal(0, 0.3, (8, 2)), np.array([0.0, 0.5]))]
    return NumpyMLP(manifest, layers, "tanh")

def save(mlp, path):
    tmp = path.with_name("." + path.stem + ".tmp.npz")
    mlp.save(tmp)
    os.replace(tmp, path)

def milestone(label, step, stage, rate):
    name = f"{len(entries):02d}_{label}.npz"
    save(model(label), out / "milestones" / name)
    entries.append({"index": len(entries), "label": label, "file": name, "step": step, "stage": stage, "stage_success": rate})
    (out / "milestones.json").write_text(json.dumps(entries))

milestone("untrained", 0, "a", None)
for i in range(1, 2000):
    if (out / "STOP").exists():
        (out / "STOP").unlink()
        break
    stage = "a" if i < 4 else "b"
    with open(out / "progress.jsonl", "a") as f:
        f.write(json.dumps({"step": 4096 * i, "wall_seconds": 0.05 * i, "stage": stage, "stage_success": 0.7,
                            "episodes": i, "success": 0.3, "collision": 0.5, "timeout": 0.2, "mean_return": 0.0}) + "\\n")
    if i == 2:
        save(model("latest"), out / "latest.npz")
    if i == 4:
        milestone("stage_b", 4096 * i, "a", 0.72)
    time.sleep(0.05)
milestone("final", 4096 * i, "b", 0.4)
"""


class CheckError(AssertionError):
    pass


def check(ok: bool, what: str) -> None:
    if not ok:
        raise CheckError(what)


def call(base: str, method: str, path: str, body: object = None) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def wait_for(base: str, path: str, ready, what: str) -> dict:
    end = time.monotonic() + TIMEOUT
    while time.monotonic() < end:
        status, body = call(base, "GET", path)
        check(status == 200, f"{path} answered {status} {body}")
        if ready(body):
            return body
        time.sleep(0.1)
    raise CheckError(f"timed out waiting for {what}: {body}")


def run_checks(base: str) -> list[str]:
    out = []
    status, saved = call(base, "POST", "/api/custom/saved", DOCUMENT)
    check(status == 201, f"saving the map answered {status} {saved}")
    status, view = call(base, "POST", "/api/train/start", {"map": saved["file"], "total_timesteps": 20_000, "n_envs": 1})
    check(status == 202 and view["running"] and view["map_name"] == DOCUMENT["name"], f"start answered {status} {view}")
    run = view["run"]
    out.append(f"started run {run} on {saved['file']}")

    p = wait_for(base, "/api/train/progress", lambda b: b.get("stage") == "b", "stage b in the progress")
    check(p["run"] == run and p["running"] and p["series"] and p["steps_per_second"] > 0, f"progress {p}")
    check([c["stage"] for c in p["stage_changes"]] == ["a", "b"] and p["stage_text"], f"stages {p['stage_changes']}")
    m = wait_for(base, "/api/train/milestones", lambda b: len(b["milestones"]) >= 2, "the stage_b milestone")
    check(m["latest"] == f"run:{run}/latest" and m["scene"].startswith("upload:"), f"milestones {m}")
    check([x["label"] for x in m["milestones"]] == ["untrained", "stage_b"], f"labels {m['milestones']}")
    out.append(f"progress at step {p['step']}, stage {p['stage_number']} of {p['stage_count']}: {p['stage_text']}")

    status, view = call(base, "POST", "/api/train/stop")
    check(status == 200 and view["stopping"], f"stop answered {status} {view}")
    view = wait_for(base, "/api/train/status", lambda b: not b["running"], "the run to stop")
    check(view["returncode"] == 0, f"the fake trainer ended with {view['returncode']}: {view['lines'][-5:]}")
    m = call(base, "GET", "/api/train/milestones")[1]
    labels = [x["label"] for x in m["milestones"]]
    check(labels == ["untrained", "stage_b", "final"], f"labels after stopping {labels}")
    out.append(f"stopped; milestones {', '.join(labels)}")

    model = m["milestones"][-1]["model"]
    status, view = call(base, "POST", "/api/sessions", {"scene": m["scene"], "seed": m["seed"], "driver": "model:" + model})
    check(status == 201, f"loading {model} answered {status} {view}")
    driven = 0
    while driven < DRIVE_STEPS:
        status, body = call(base, "POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": CHUNK})
        check(status == 200, f"stepping answered {status} {body}")
        frame = body["frame"]
        check(not frame.get("driver_error"), f"the model failed: {frame.get('driver_error')}")
        check(all(math.isfinite(v) for v in frame["ego"]["pose"]), f"bad ego pose {frame['ego']['pose']}")
        driven += CHUNK
        if frame["done"]:
            check(call(base, "POST", f"/api/sessions/{view['id']}/control", {"cmd": "reset"})[0] == 200, "reset failed")
    call(base, "DELETE", f"/api/sessions/{view['id']}")
    out.append(f"drove {model} {driven} steps on {m['scene']}")
    return out


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        fake = tmp_path / "fake_train_goal.py"
        fake.write_text(FAKE_TRAINER)
        server = SimServer(port=0, scenes_dir=ROOT / "scenes", models_dir=tmp_path / "models", allow_train=True,
                           goal_train_command=[sys.executable, str(fake)], custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
        serve_in_thread(server)
        try:
            lines = run_checks(f"http://127.0.0.1:{server.port}")
        except CheckError as e:
            print("error:", e, file=sys.stderr)
            return 1
        finally:
            server.shutdown()
            server.server_close()
    for line in lines:
        print(line)
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
