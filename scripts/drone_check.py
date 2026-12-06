"""End-to-end check of the drone on a real server.

    python scripts/drone_check.py

Starts ``python -m synthax.server`` on a free port, opens a drone session on an easy obstacle
field with the autopilot, flies it through the API for up to 600 control steps, checks that
every frame is valid JSON without NaN, and that the drone arrives without touching anything,
and stops the server. Exits 0 and prints a summary when the drone arrives, else 1 with what
went wrong.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import urllib.error
import urllib.request

SESSION = {"scene": "drone", "params": {"scene": "field_easy"}, "seed": 60000, "driver": "autopilot"}
STEPS, CHUNK = 600, 30
FRAME_KEYS = {"kind", "step", "done", "driver_status", "drone", "goal", "boxes", "path", "hud"}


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
    check(frame["kind"] == "drone", f"not a drone frame: {frame['kind']!r}")
    json.dumps(frame, allow_nan=False)  # raises ValueError on NaN or infinity
    check(all(math.isfinite(v) for v in frame["drone"]["position"]), f"bad drone position {frame['drone']['position']}")


def run_checks(base: str) -> list[str]:
    status, view = call(base, "POST", "/api/sessions", SESSION)
    check(status == 201, f"opening a drone session answered {status} {view}")
    frame = view["frame"]
    check_frame(frame)
    start = frame["hud"]["goal_distance"]
    out = [f"opened {SESSION['params']['scene']} seed {SESSION['seed']} with {len(frame['boxes'])} boxes, {start:.2f} m to the goal"]

    while frame["step"] < STEPS and not frame["done"]:
        status, body = call(base, "POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": CHUNK})
        check(status == 200, f"stepping answered {status} {body}")
        frame = body["frame"]
        check_frame(frame)
    call(base, "DELETE", f"/api/sessions/{view['id']}")
    hud = frame["hud"]
    check(
        hud["success"],
        f"the drone did not arrive after {frame['step']} steps: {frame['driver_status'] or 'no status'}, "
        f"{hud['goal_distance']:.2f} m from the goal, touching {hud['collided_with']}",
    )
    out.append(f"arrived after {frame['step']} steps ({hud['time']:.1f} s), closest to a box {hud['min_clearance']:.2f} m")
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
    print("drone check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
