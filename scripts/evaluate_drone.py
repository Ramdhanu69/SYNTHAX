"""Evaluate the drone autopilot and the random baseline on held-out drone scenes.

    python scripts/evaluate_drone.py
    python scripts/evaluate_drone.py --episodes 20 --scenes tunnel --out runs/drone_eval.json

One deterministic episode per seed (seeds 60000 to 60099 by default), the seed being both the
environment and the level seed, as the server's evaluation jobs run them. Prints success,
collision and timeout rates with Wilson 95% intervals per scene and pilot, and with ``--out``
writes every episode and the summary as JSON.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from synthax.drone.env import DroneEnv
from synthax.drone.scenes import SCENES
from synthax.eval.stats import wilson
from synthax.models.builtin import RandomModel
from synthax.server.evaljobs import AutopilotModel, run_episode

PILOTS = {"autopilot": AutopilotModel, "random": RandomModel}
OUTCOMES = ("success", "collision", "timeout", "error")


def rates(rows: list[dict]) -> dict:
    n = len(rows)
    out: dict = {"episodes": n}
    for outcome in OUTCOMES:
        k = sum(r["outcome"] == outcome for r in rows)
        out[outcome] = {"count": k, "rate": k / n, "ci": list(wilson(k, n))}
    out["mean_steps"] = sum(r["steps"] for r in rows) / n
    return out


def evaluate(scenes: list[str], seeds: range) -> dict:
    results: dict = {}
    for scene in scenes:
        env = DroneEnv(scene)
        try:
            for pilot, factory in PILOTS.items():
                rows = [run_episode(env, factory, seed, seed) for seed in seeds]
                results[f"{scene}/{pilot}"] = {"summary": rates(rows), "episodes": rows}
        finally:
            env.close()
    return results


def table(results: dict) -> str:
    def cell(r: dict) -> str:
        lo, hi = r["ci"]
        return f"{r['rate']:.0%} [{lo:.0%}, {hi:.0%}]"

    lines = ["| scene / pilot | n | success | collision | timeout |", "|---|---|---|---|---|"]
    for name, res in results.items():
        s = res["summary"]
        lines.append(f"| {name} | {s['episodes']} | {cell(s['success'])} | {cell(s['collision'])} | {cell(s['timeout'])} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--episodes", type=int, default=100)
    parser.add_argument("--seed-start", type=int, default=60000)
    parser.add_argument("--scenes", nargs="+", choices=list(SCENES), default=list(SCENES))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    seeds = range(args.seed_start, args.seed_start + args.episodes)
    start = time.time()
    results = evaluate(args.scenes, seeds)
    print(table(results))
    print(f"seeds {seeds.start} to {seeds.stop - 1}, {time.time() - start:.0f} s")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"seeds": [seeds.start, seeds.stop - 1], "results": results}, indent=1), encoding="utf-8")
    return results


if __name__ == "__main__":
    main()
