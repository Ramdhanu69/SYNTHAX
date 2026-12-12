"""Time the app's server through its API: steps per second and request latency for three kinds of session.

python scripts/benchmark_app.py [--steps 600] [--json]

Starts a server in this process on a free port, then drives a junction session (oracle), a custom map session (path
follower) and a drone session (autopilot), ``CHUNK`` steps per request. An episode that ends is reset and continued.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request
from typing import Any

from synthax.server.http_server import SimServer, serve_in_thread

CHUNK = 10  # control steps per request
DOCUMENT = {
    "name": "benchmark",
    "size": [8, 5],
    "obstacles": [{"kind": "box", "x": 4, "y": 3.2, "w": 1, "h": 1, "yaw": 0}],
    "start": [1, 2, 0],
    "goal": [7, 2],
    "route": [[4, 1.6]],
}
SESSIONS = {
    "junction": ("/api/sessions", {"scene": "junction", "params": {"traffic_level": 1}, "seed": 40000, "driver": "oracle"}),
    "custom map": ("/api/custom/load", {"document": DOCUMENT, "driver": "path", "seed": 40000}),
    "drone": ("/api/sessions", {"scene": "drone", "params": {"scene": "field_easy"}, "seed": 60000, "driver": "autopilot"}),
}


def call(base: str, method: str, path: str, body: object = None) -> Any:
    data = None if body is None else json.dumps(body).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    request = urllib.request.Request(base + path, data=data, method=method, headers=headers)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def time_session(base: str, path: str, body: dict[str, Any], steps: int) -> dict[str, Any]:
    """Drive one session for ``steps`` control steps; only the step requests are timed."""
    view = call(base, "POST", path, body)
    control, frame = f"/api/sessions/{view['id']}/control", view["frame"]
    latencies: list[float] = []
    done_steps = episodes = 0
    try:
        while done_steps < steps:
            if frame["done"]:
                frame = call(base, "POST", control, {"cmd": "reset"})["frame"]
                episodes += 1
            before = frame["step"]
            start = time.perf_counter()
            frame = call(base, "POST", control, {"cmd": "step", "n": min(CHUNK, steps - done_steps)})["frame"]
            latencies.append(time.perf_counter() - start)
            if frame["step"] <= before:
                raise RuntimeError(f"the session stopped advancing at step {before}")
            done_steps += frame["step"] - before
    finally:
        call(base, "DELETE", f"/api/sessions/{view['id']}")
    return {
        "steps": done_steps, "requests": len(latencies), "resets": episodes,
        "steps_per_second": done_steps / sum(latencies), "median_latency_ms": 1000 * statistics.median(latencies),
    }


def benchmark(steps: int) -> dict[str, dict[str, Any]]:
    server = SimServer(port=0)
    thread = serve_in_thread(server)
    try:
        base = f"http://127.0.0.1:{server.port}"
        return {name: time_session(base, path, body, steps) for name, (path, body) in SESSIONS.items()}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark the app's server through its API.")
    parser.add_argument("--steps", type=int, default=600, help="control steps per session type (default: 600)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)
    if args.steps < 1:
        parser.error("--steps must be at least 1")
    results = benchmark(args.steps)
    if args.json:
        print(json.dumps(results, indent=1))
        return 0
    print(f"{'session':<12}{'steps':>7}{'steps/s':>10}{f'median ms per {CHUNK} steps':>26}")
    for name, r in results.items():
        print(f"{name:<12}{r['steps']:>7}{r['steps_per_second']:>10.0f}{r['median_latency_ms']:>26.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
