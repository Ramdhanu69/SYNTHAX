"""Command-line wrapper to summarize a trace JSON file and optionally export CSV."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from synthax.sim.trace import load_trace
from synthax.sim.trace_tools import summarize_trace, trace_to_csv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarize a simulation trace JSON file.")
    parser.add_argument("trace_file", type=Path, help="Path to the trace JSON file.")
    parser.add_argument("--csv", type=Path, default=None, help="Optional CSV output path.")
    args = parser.parse_args(argv)

    try:
        trace = load_trace(args.trace_file)
        summary = summarize_trace(trace)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    clearance = f"{summary.min_clearance:.3f} m" if summary.min_clearance is not None else "n/a"
    print(f"scene: {summary.scene}")
    print(f"frames: {summary.num_frames}")
    print(f"duration: {summary.duration:.3f} s")
    print(f"min_clearance: {clearance}")
    print(f"collisions: {summary.collisions}")
    print(f"actor_collisions: {summary.actor_collisions}")
    print(f"goal_reached: {summary.goal_reached}")

    if args.csv is not None:
        out = trace_to_csv(trace, args.csv)
        print(f"csv: {out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
