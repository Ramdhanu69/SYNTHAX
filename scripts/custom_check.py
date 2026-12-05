"""End-to-end check of custom maps on a real server.

    python scripts/custom_check.py

Starts ``python -m synthax.server`` on a free port, validates and loads a small custom map
(one box, a route around it) with the path follower, runs 200 control steps through the
API, checks that every frame is valid JSON without NaN, that the car gains on the goal and
touches nothing, and stops the server. Exits 0 and prints a summary when all is well, else
1 with the failed check.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import urllib.error
import urllib.request

DOCUMENT = {
    "name": "custom check",
    "size": [8, 5],
    "obstacles": [{"kind": "box", "x": 4, "y": 3.2, "w": 1, "h": 1, "yaw": 0}],
    "start": [1, 2, 0],
    "goal": [7, 2],
    "route": [[4, 1.6]],
}
STEPS, CHUNK = 200, 20
FRAME_KEYS = {"step", "time", "done", "running", "driver", "driver_status", "vehicles", "ego", "goal", "lidar", "objects", "hud"}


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


def check_frame(frame: dict) -> None:
    check(FRAME_KEYS <= set(frame), f"frame keys missing: {sorted(FRAME_KEYS - set(frame))}")
    json.dumps(frame, allow_nan=False)  # raises ValueError on NaN or infinity
    check(all(math.isfinite(v) for v in frame["ego"]["pose"]), f"bad ego pose {frame['ego']['pose']}")


def run_checks(base: str) -> list[str]:
    out = []
    status, body = call(base, "POST", "/api/custom/validate", DOCUMENT)
    check(status == 200 and body == {"valid": True, "errors": []}, f"validate answered {status} {body}")
    status, view = call(base, "POST", "/api/custom/load", {"document": DOCUMENT, "driver": "path"})
    check(status == 201 and view["scene_id"].startswith("upload:"), f"load answered {status} {view}")
    frame = view["frame"]
    check_frame(frame)
    start = frame["hud"]["goal_distance"]
    out.append(f"loaded {view['scene_id']} ({view['scene']['name']}), {start:.2f} m to the goal")

    steps = 0
    while steps < STEPS and not frame["done"]:
        status, body = call(base, "POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": CHUNK})
        check(status == 200, f"stepping answered {status} {body}")
        frame = body["frame"]
        check_frame(frame)
        steps = frame["step"]
    call(base, "DELETE", f"/api/sessions/{view['id']}")
    hud = frame["hud"]
    check(hud["collided_with"] is None, f"the car hit {hud['collided_with']}")
    check(start - hud["goal_distance"] > 3.0 or hud["success"], f"the car gained only {start - hud['goal_distance']:.2f} m on the goal")
    out.append(f"ran {steps} steps with the path follower: {hud['goal_distance']:.2f} m to the goal, success {hud['success']}")
    return out


def main() -> int:
    cmd = [sys.executable, "-m", "synthax.server", "--port", "0"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = proc.stdout.readline().strip() if proc.stdout else ""
        if not line.startswith("serving on http://127.0.0.1:"):
            print(f"FAIL: the server did not start: {line!r} {proc.stderr.read() if proc.poll() is not None else ''}")
            return 1
        lines = run_checks(line.split()[-1].rstrip("/"))
    except (CheckError, ValueError) as e:
        print(f"FAIL: {e}")
        return 1
    finally:
        proc.terminate()
        proc.wait(10)
    for text in lines:
        print("ok: " + text)
    print("custom check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
