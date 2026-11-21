"""Run the scripted oracle on a range of level seeds and write a solvability report.

Success criterion: the oracle solves at least 99% of nominal levels in physics.
Tune on development seeds 0 to 999; report on held-out seeds 10000 to 10999:

    python scripts/solvability_report.py --seeds 1000 --start-seed 10000 --out docs/solvability.md

``--params randomized`` draws domain parameters per episode at ``k = 1`` (environment
seed = level seed); ``--params hrp`` uses nominal parameters plus the HRP hidden effects
(wind and motor vibration, ``synthax.eval.HRP_EFFECTS``); ``--obstacles N`` sets the obstacle count.
Exits with status 1 if the oracle success rate is below 99%.
"""

from __future__ import annotations

import argparse
import datetime
import os
import platform
import statistics
import sys
import time
from importlib.metadata import version

from synthax.env import EnvConfig, SynthaxEnv
from synthax.eval import HRP_EFFECTS
from synthax.oracle import OraclePolicy
from synthax.randomization import RandomizationConfig

THRESHOLD = 0.99


def run(seeds: range, config: EnvConfig) -> list[dict]:
    env = SynthaxEnv(config)
    oracle = OraclePolicy(env)
    results = []
    for seed in seeds:
        obs, info = env.reset(seed=seed, options={"level_seed": seed})
        total = 0.0
        terminated = truncated = False
        while not (terminated or truncated):
            obs, reward, terminated, truncated, info = env.step(oracle(obs))
            total += reward
        if info["success"]:
            outcome = "success"
        elif oracle.path is None:
            outcome = "no route"
        elif info["collided"]:
            outcome = "collision"
        else:
            outcome = "timeout"
        results.append(
            {
                "seed": seed,
                "outcome": outcome,
                "steps": info["episode_steps"],
                "return": total,
                "params": info["domain_params"],
            }
        )
    env.close()
    return results


def report(results: list[dict], seeds: range, seconds: float, command: str, setting: str) -> tuple[str, float]:
    n = len(results)
    solved = [r for r in results if r["outcome"] == "success"]
    rate = len(solved) / n
    count = {k: sum(r["outcome"] == k for r in results) for k in ("collision", "timeout", "no route")}
    if solved:
        median_steps = statistics.median(r["steps"] for r in solved)
        steps_text = f"{median_steps:g} ({median_steps / EnvConfig().control_hz:.1f} s simulated)"
        return_text = f"{statistics.mean(r['return'] for r in solved):.2f}"
    else:
        steps_text = return_text = "n/a"
    failed = [f"{r['seed']} ({r['outcome']})" for r in results if r["outcome"] != "success"]
    versions = ", ".join(f"{pkg} {version(pkg)}" for pkg in ("pybullet", "gymnasium", "numpy"))
    lines = [
        "# Solvability report",
        "",
        f"Generated {datetime.date.today().isoformat()} by `{command}`.",
        f"{setting}, force-based actuation.",
        "",
        "| Measure | Value |",
        "| --- | --- |",
        f"| Levels tested | {n} (seeds {seeds.start} to {seeds.stop - 1}) |",
        f"| Planned route | {(n - count['no route']) / n:.1%} |",
        f"| **Oracle solved in physics** | **{rate:.1%}** (threshold {THRESHOLD:.0%}: "
        f"{'PASS' if rate >= THRESHOLD else 'FAIL'}) |",
        f"| Failures: collision | {count['collision']} |",
        f"| Failures: timeout | {count['timeout']} |",
        f"| Failures: no route | {count['no route']} |",
        f"| Median steps to goal | {steps_text} |",
        f"| Mean return, solved episodes | {return_text} |",
        f"| Wall-clock time | {seconds:.1f} s |",
        f"| Machine | {platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs, "
        f"{platform.platform()} |",
        f"| Software | Python {platform.python_version()}, {versions} |",
        "",
        "Failed seeds: " + (", ".join(failed) if failed else "none") + ".",
        "",
    ]
    return "\n".join(lines), rate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=1000, help="number of level seeds")
    parser.add_argument("--start-seed", type=int, default=10000, help="first level seed")
    parser.add_argument("--out", default="docs/solvability.md", help="Markdown report path")
    parser.add_argument("--params", choices=("nominal", "randomized", "hrp"), default="nominal")
    parser.add_argument("--obstacles", type=int, default=EnvConfig().n_obstacles)
    args = parser.parse_args()

    randomization = RandomizationConfig() if args.params == "randomized" else None
    hidden = HRP_EFFECTS if args.params == "hrp" else None
    config = EnvConfig(n_obstacles=args.obstacles, randomization=randomization, hidden_effects=hidden)
    setting = (
        f"{args.obstacles} obstacles, "
        + ("domain parameters randomized at k = 1 (default registry)" if randomization else "nominal domain parameters")
        + (f", HRP hidden effects {hidden}" if hidden else "")
    )
    seeds = range(args.start_seed, args.start_seed + args.seeds)
    start = time.perf_counter()
    results = run(seeds, config)
    seconds = time.perf_counter() - start
    command = (
        f"python scripts/solvability_report.py --seeds {args.seeds} --start-seed {args.start_seed} "
        f"--params {args.params} --obstacles {args.obstacles} --out {args.out}"
    )
    text, rate = report(results, seeds, seconds, command, setting)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)
    sys.exit(0 if rate >= THRESHOLD else 1)


if __name__ == "__main__":
    main()
