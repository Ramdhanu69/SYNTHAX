"""Evaluate a trained PPO policy on a range of level seeds, one episode per level.

Randomization is off (nominal parameters) and the policy is deterministic. Example:

    python scripts/evaluate_policy.py --model runs/model_a/best_model.zip --seeds 1000 \
        --start-seed 10000 --out docs/model_a.md --json

Exits with status 1 if the success rate is below ``--target`` (default 0.90).
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import platform
import statistics
import sys
import time
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import gymnasium as gym
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

import synthax  # noqa: F401  (registers Synthax-v0)
from synthax.env import EnvConfig

SOLVABILITY = Path(__file__).resolve().parent.parent / "docs" / "solvability.md"
PACKAGES = ("pybullet", "gymnasium", "numpy", "torch", "stable-baselines3", "tensorboard")


def versions() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for pkg in PACKAGES:
        try:
            out[pkg] = version(pkg)
        except PackageNotFoundError:  # tensorboard is optional
            out[pkg] = "not installed"
    return out


def machine() -> str:
    return f"{platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs, {platform.platform()}"


def run_episodes(model, env: gym.Env, seeds: range, norm=None) -> list[dict]:
    """One deterministic episode per level seed; ``env`` is a ``Synthax-v0`` instance.

    ``norm`` is the training ``VecNormalize`` (or None); its observation statistics are applied.
    Returns are always the raw environment rewards.
    """
    results = []
    for seed in seeds:
        obs, info = env.reset(seed=seed, options={"level_seed": seed})
        total = 0.0
        terminated = truncated = False
        while not (terminated or truncated):
            action, _ = model.predict(obs if norm is None else norm.normalize_obs(obs), deterministic=True)
            obs, reward, terminated, truncated, info = env.step(action)
            total += reward
        outcome = "success" if info["success"] else "collision" if info["collided"] else "timeout"
        results.append({"seed": seed, "outcome": outcome, "steps": info["episode_steps"], "return": total})
    return results


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion (95% by default)."""
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(results: list[dict]) -> dict:
    n = len(results)
    count = {k: sum(r["outcome"] == k for r in results) for k in ("success", "collision", "timeout")}
    solved = [r for r in results if r["outcome"] == "success"]
    low, high = wilson(count["success"], n)
    return {
        "episodes": n,
        "success": count["success"],
        "collision": count["collision"],
        "timeout": count["timeout"],
        "success_rate": count["success"] / n,
        "collision_rate": count["collision"] / n,
        "timeout_rate": count["timeout"] / n,
        "success_ci95": [low, high],
        "mean_return": statistics.mean(r["return"] for r in results),
        "mean_return_solved": statistics.mean(r["return"] for r in solved) if solved else None,
        "median_steps_solved": statistics.median(r["steps"] for r in solved) if solved else None,
    }


def oracle_rows() -> list[str]:
    """The oracle's figures, copied from docs/solvability.md."""
    if not SOLVABILITY.exists():
        return ["docs/solvability.md not found"]
    keys = ("Oracle solved in physics", "Median steps to goal", "Mean return")
    rows = []
    for line in SOLVABILITY.read_text(encoding="utf-8").splitlines():
        cells = [c.strip().replace("*", "") for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[0].startswith(keys):
            rows.append(f"{cells[0]}: {cells[1]}")
    return rows


def report(summary: dict, args: argparse.Namespace, seconds: float, seeds: range) -> str:
    s = summary
    passed = s["success_rate"] >= args.target
    low, high = s["success_ci95"]
    median = s["median_steps_solved"]
    median_text = f"{median:g} ({median / EnvConfig().control_hz:.1f} s simulated)" if median is not None else "n/a"
    solved_return = f"{s['mean_return_solved']:.2f}" if s["mean_return_solved"] is not None else "n/a"
    ver = ", ".join(f"{k} {v}" for k, v in versions().items())
    lines = [
        "# Policy evaluation",
        "",
        f"Generated {datetime.date.today().isoformat()}. Model `{args.model}`, nominal parameters "
        "(randomization off), deterministic policy, one episode per level."
        + (f" VecNormalize statistics `{args.vecnormalize}`." if args.vecnormalize else ""),
        "",
        "| Measure | Value |",
        "| --- | --- |",
        f"| Levels | {s['episodes']} (seeds {seeds.start} to {seeds.stop - 1}) |",
        f"| **Success** | **{s['success']} / {s['episodes']} = {s['success_rate']:.1%}** "
        f"(target {args.target:.0%}: {'PASS' if passed else 'FAIL'}) |",
        f"| Success, Wilson 95% interval | {low:.1%} to {high:.1%} |",
        f"| Collisions | {s['collision']} ({s['collision_rate']:.1%}) |",
        f"| Timeouts | {s['timeout']} ({s['timeout_rate']:.1%}) |",
        f"| Mean return, all episodes | {s['mean_return']:.2f} |",
        f"| Mean return, successes | {solved_return} |",
        f"| Median steps to goal, successes | {median_text} |",
        f"| Wall-clock time | {seconds:.1f} s |",
        f"| Machine | {machine()} |",
        f"| Software | {ver} |",
        "",
        "Oracle, for reference (`docs/solvability.md`):",
        "",
        *[f"- {row}" for row in oracle_rows()],
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="path to a PPO .zip file")
    parser.add_argument("--seeds", type=int, default=1000, help="number of level seeds")
    parser.add_argument("--start-seed", type=int, default=10000, help="first level seed")
    parser.add_argument("--out", help="Markdown report path")
    parser.add_argument("--json", action="store_true", help="also write the numbers next to --out, with .json")
    parser.add_argument("--target", type=float, default=0.90, help="success rate needed for exit status 0")
    parser.add_argument("--vecnormalize", help="VecNormalize statistics saved with the model (.pkl)")
    args = parser.parse_args(argv)
    if args.json and not args.out:
        parser.error("--json needs --out")

    model = PPO.load(args.model, device="cpu")
    seeds = range(args.start_seed, args.start_seed + args.seeds)
    env = gym.make("Synthax-v0")
    norm = None
    if args.vecnormalize:
        norm = VecNormalize.load(args.vecnormalize, DummyVecEnv([lambda: gym.make("Synthax-v0")]))
        norm.training = False
    start = time.perf_counter()
    results = run_episodes(model, env, seeds, norm)
    seconds = time.perf_counter() - start
    env.close()

    summary = summarize(results)
    text = report(summary, args, seconds, seeds)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if args.json:
        data = {
            "model": args.model,
            "vecnormalize": args.vecnormalize,
            "seeds": [seeds.start, seeds.stop - 1],
            "target": args.target,
            "seconds": seconds,
            "machine": machine(),
            "versions": versions(),
            **summary,
            "failed": [{"seed": r["seed"], "outcome": r["outcome"]} for r in results if r["outcome"] != "success"],
        }
        Path(args.out).with_suffix(".json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return 0 if summary["success_rate"] >= args.target else 1


if __name__ == "__main__":
    sys.exit(main())
