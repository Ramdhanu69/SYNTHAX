"""Check the demo view's data end to end through the live server's API.

    python scripts/demo_check.py [--steps 150] [--seed 40048] [--traffic-level 1]

Starts ``python -m synthax.server --port 0`` (a free port on 127.0.0.1), opens a junction
session with the oracle driver, runs it ``--steps`` control steps through the control API,
then checks that every frame carries detected objects and HUD fields, that the scene
carries the overlays, and that the trace has every step. Prints each problem and exits 1 if
there is any, else prints a summary and exits 0. Stops the server either way.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CHUNK = 10  # control steps per request
OBJECT_KEYS = {"id", "kind", "position", "velocity", "distance", "tca", "dca", "risk"}
HUD_KEYS = {"speed", "goal_distance", "time", "collided_with", "success", "intent"}
OVERLAY_KEYS = {"route", "stop_line", "zone", "lanes", "intent"}


def start_server(timeout: float = 60.0) -> tuple[subprocess.Popen, str]:
    """The server process and its base URL, once it prints the address it listens on."""
    proc = subprocess.Popen(
        [sys.executable, "-m", "synthax.server", "--port", "0", "--scenes", str(ROOT / "scenes")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT,
    )
    found: list[str] = []

    def read() -> None:
        for line in proc.stdout:
            m = re.search(r"serving on (http://127\.0\.0\.1:\d+)/", line)
            if m:
                found.append(m.group(1))
                break

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    reader.join(timeout)
    if not found:
        proc.kill()
        raise RuntimeError("the server did not start")
    return proc, found[0]


def call(base: str, method: str, path: str, body: Any = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path}: {e.code} {e.read().decode(errors='replace')}") from None


def check_frame(frame: dict[str, Any]) -> list[str]:
    where = f"step {frame.get('step')}"
    problems = []
    if not isinstance(frame.get("objects"), list):
        return [f"{where}: no objects list"]
    for obj in frame["objects"]:
        if set(obj) != OBJECT_KEYS or obj["risk"] not in (0, 1, 2):
            problems.append(f"{where}: object {obj.get('id')} has keys {sorted(obj)}")
    missing = HUD_KEYS - set(frame.get("hud", {}))
    if missing:
        problems.append(f"{where}: HUD lacks {sorted(missing)}")
    if not isinstance(frame.get("driver_status"), str) or not frame["driver_status"]:
        problems.append(f"{where}: no driver status")
    ego = frame.get("ego", {})
    if not {"pose", "speed", "yaw_rate"} <= set(ego):
        problems.append(f"{where}: ego lacks pose, speed or yaw rate")
    return problems


def check(base: str, steps: int, seed: int, level: int) -> tuple[list[str], dict[str, Any]]:
    problems: list[str] = []
    made = call(base, "POST", "/api/sessions", {"scene": "junction", "params": {"seed": seed, "traffic_level": level}, "seed": seed, "driver": "oracle"})
    sid, scene = made["id"], made["scene"]
    overlays = scene.get("overlays", {})
    if set(overlays) != OVERLAY_KEYS:
        problems.append(f"scene overlays have keys {sorted(overlays)}")
    elif len(overlays["route"]) < 2 or overlays["stop_line"] is None or overlays["intent"] is None:
        problems.append("scene overlays lack the route, the stop line or the intent")
    frames = [made["frame"]]
    done = 0
    while done < steps and not frames[-1]["done"]:
        n = min(CHUNK, steps - done)
        frames.append(call(base, "POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": n})["frame"])
        done += n
    for frame in frames:
        problems += check_frame(frame)
    seen = sum(1 for f in frames if f.get("objects"))
    if not seen:
        problems.append("no frame detected any object")
    trace = call(base, "GET", f"/api/sessions/{sid}/trace")
    last = frames[-1]["step"]
    if set(trace) != {"scene", "dt", "frames"} or len(trace["frames"]) != last + 1:
        problems.append(f"the trace has {len(trace.get('frames', []))} frames, expected {last + 1}")
    elif any("ego" not in f["poses"] for f in trace["frames"]):
        problems.append("a trace frame lacks the ego pose")
    playlist = call(base, "GET", "/api/demo")
    call(base, "DELETE", f"/api/sessions/{sid}")
    summary = {
        "scene": scene["name"], "steps": last, "frames": len(frames), "frames_with_objects": seen,
        "trace_frames": len(trace.get("frames", [])), "playlist_entries": len(playlist.get("entries", [])),
        "final_status": frames[-1].get("driver_status"),
    }
    return problems, summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--steps", type=int, default=150)
    parser.add_argument("--seed", type=int, default=40048)
    parser.add_argument("--traffic-level", type=int, default=1, choices=range(4))
    args = parser.parse_args(argv)
    proc, base = start_server()
    try:
        problems, summary = check(base, args.steps, args.seed, args.traffic_level)
    finally:
        proc.terminate()
        proc.wait(timeout=30)
    for p in problems:
        print("FAIL", p)
    if problems:
        return 1
    print("ok", json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
