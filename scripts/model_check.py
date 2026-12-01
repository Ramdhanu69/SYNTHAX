"""End-to-end check of bring-your-own-model on a real server.

    python scripts/model_check.py

Starts ``python -m synthax.server`` on a free port with an empty temporary models folder,
uploads a tiny generated .npz model, drives a short live junction session with it, runs a
5-episode evaluation job of the oracle against it, checks every answer, and stops the
server. Exits 0 and prints a summary when all is well, else 1 with the failed check.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from synthax.models.numpy_mlp import NumpyMLP

OBS_DIM, ACTION_DIM = 39, 2  # Synthax-Junction-v0 with its default perception


class CheckError(AssertionError):
    pass


def check(ok: bool, what: str) -> None:
    if not ok:
        raise CheckError(what)


def tiny_model(path: Path) -> None:
    rng = np.random.default_rng(0)
    manifest = {
        "name": "model-check", "env_id": "Synthax-Junction-v0", "obs_dim": OBS_DIM, "action_dim": ACTION_DIM,
        "action_low": [-1.0] * ACTION_DIM, "action_high": [1.0] * ACTION_DIM, "obs_norm": None,
        "created": "2026-12-01T00:00:00+00:00", "source": "numpy",
    }
    layers = [(rng.normal(0, 0.1, (OBS_DIM, 8)), np.zeros(8)), (rng.normal(0, 0.1, (8, ACTION_DIM)), np.array([0.0, 0.4]))]
    NumpyMLP(manifest, layers, "tanh").save(path)


def call(base: str, method: str, path: str, body: object = None, raw: bytes | None = None) -> tuple[int, dict]:
    data, headers = None, {}
    if raw is not None:
        data, headers = raw, {"Content-Type": "application/octet-stream"}
    elif body is not None:
        data, headers = json.dumps(body).encode(), {"Content-Type": "application/json"}
    req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def run_checks(base: str, model_file: Path) -> list[str]:
    out = []
    status, body = call(base, "POST", "/api/models/upload?filename=model_check.npz", raw=model_file.read_bytes())
    check(status == 201 and body["id"].startswith("npz:upload-"), f"upload answered {status} {body}")
    mid = body["id"]
    status, body = call(base, "GET", "/api/models?scene=junction")
    entry = next((m for m in body.get("models", []) if m["id"] == mid), None)
    check(status == 200 and entry is not None and entry["compatible"], f"the uploaded model is not listed as fitting: {body}")
    out.append(f"uploaded {mid}, listed as fitting the junction")

    request = {"scene": "junction", "params": {"seed": 60000, "traffic_level": 1}, "seed": 60000, "driver": f"model:{mid}"}
    status, view = call(base, "POST", "/api/sessions", request)
    check(status == 201, f"session answered {status} {view}")
    status, body = call(base, "POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 30})
    frame = body.get("frame", {})
    check(status == 200 and frame.get("driver_error") is None, f"stepping answered {status} {body}")
    check(frame["step"] == 30 or frame["done"], f"the session ran {frame.get('step')} steps, not 30")
    check(frame["ego"]["speed"] > 0.0, "the model's throttle did not move the car")
    call(base, "DELETE", f"/api/sessions/{view['id']}")
    out.append(f"drove a live session for {frame['step']} steps at {frame['ego']['speed']:.2f} m/s")

    status, job = call(base, "POST", "/api/eval", {"models": ["oracle", mid], "traffic_level": 0, "episodes": 5, "seed_start": 60000})
    check(status == 202, f"eval answered {status} {job}")
    end = time.monotonic() + 120
    while job["status"] == "running" and time.monotonic() < end:
        time.sleep(0.2)
        status, job = call(base, "GET", f"/api/eval/{job['id']}")
    check(job["status"] == "done", f"the job ended as {job['status']} ({job.get('error')})")
    oracle, mine = job["results"]["oracle"], job["results"][mid]
    check(oracle["episodes"] == 5 and mine["episodes"] == 5, "the job did not run 5 episodes per model")
    check(oracle["success_rate"] == 1.0, f"the oracle succeeded in {oracle['success_rate']:.0%} of an empty junction")
    seeds = [[r["seed"] for r in job["episodes"][m]] for m in ("oracle", mid)]
    check(seeds[0] == seeds[1] == list(range(60000, 60005)), f"the models met different seeds: {seeds}")
    (pair,) = job["comparisons"]
    check(pair["seeds"] == 5 and 0.0 <= pair["p_b_better"] <= 1.0, f"bad comparison {pair}")
    lo, hi = oracle["success_ci"]
    out.append(
        f"evaluated 5 seeds: oracle {oracle['success_rate']:.0%} ({lo:.0%} to {hi:.0%}), model {mine['success_rate']:.0%}, "
        f"difference {pair['diff']:+.0%}, one-sided p = {pair['p_b_better']:.3f}"
    )
    return out


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        model_file = Path(tmp) / "model_check.npz"
        tiny_model(model_file)
        cmd = [sys.executable, "-m", "synthax.server", "--port", "0", "--models", str(Path(tmp) / "models")]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            line = proc.stdout.readline().strip() if proc.stdout else ""
            if not line.startswith("serving on http://127.0.0.1:"):
                print(f"FAIL: the server did not start: {line!r} {proc.stderr.read() if proc.poll() is not None else ''}")
                return 1
            lines = run_checks(line.split()[-1].rstrip("/"), model_file)
        except CheckError as e:
            print(f"FAIL: {e}")
            return 1
        finally:
            proc.terminate()
            proc.wait(10)
    for text in lines:
        print("ok: " + text)
    print("model check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
