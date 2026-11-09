"""Validity-guard sweep over the default registry, every draw with the physics probe.

Runs the guard on all 2^7 = 128 corners of the parameter box, once at the training
range and once at the hard limits, then on ``--draws`` random draws at k = 1.
Reports the NaN count, the maximum tilt, the weakest speed and yaw response, and
every rejection. Exits with status 1 if any corner is rejected or any state is NaN.

    python scripts/corner_sweep.py --draws 1000
"""

from __future__ import annotations

import argparse
import itertools
import math
import platform
import sys
import time

import numpy as np

from synthax.randomization import DomainParams, ParamSampler, default_registry
from synthax.randomization.guard import check, probe_reason, run_probe


def sweep(name: str, param_sets: list[DomainParams]) -> tuple[int, list[str]]:
    nan = 0
    max_tilt, min_speed, min_yaw = 0.0, math.inf, math.inf
    rejections = []
    start = time.perf_counter()
    for params in param_sets:
        result = run_probe(params)
        _, reason = check(params)
        reason = reason or probe_reason(result)
        nan += not result["finite"]
        if result["finite"]:
            max_tilt = max(max_tilt, result["max_tilt_deg"])
            min_speed = min(min_speed, result["speed_fraction"])
            min_yaw = min(min_yaw, result["yaw_fraction"])
        if reason:
            rejections.append(f"{name}: {reason}: {params.to_dict()}")
    print(f"| {name} | {len(param_sets)} | {nan} | {max_tilt:.2f} | {min_speed:.3f} | {min_yaw:.3f} "
          f"| {len(rejections)} | {time.perf_counter() - start:.0f} s |")
    return nan, rejections


def corners(bounds: list[tuple[float, float]]) -> list[DomainParams]:
    names = [spec.name for spec in default_registry()]
    return [DomainParams(**dict(zip(names, values))) for values in itertools.product(*bounds)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--draws", type=int, default=1000, help="random draws at k = 1")
    parser.add_argument("--seed", type=int, default=0, help="seed of the random draws")
    args = parser.parse_args()

    registry = default_registry()
    sampler = ParamSampler(registry, np.random.default_rng(args.seed))
    sets = {
        "Corners, training range": corners([(s.low, s.high) for s in registry]),
        "Corners, hard limits": corners([(s.hard_min, s.hard_max) for s in registry]),
        f"Random draws at k = 1 (seed {args.seed})": [sampler.sample(1.0) for _ in range(args.draws)],
    }
    print(f"Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print()
    print("| Set | Sets | NaN | Max tilt (deg) | Min speed fraction | Min yaw fraction | Rejected | Time |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- |")
    failed = False
    all_rejections = []
    for name, param_sets in sets.items():
        nan, rejections = sweep(name, param_sets)
        all_rejections += rejections
        failed |= nan > 0 or (name.startswith("Corners") and bool(rejections))
    print()
    print("Rejections:" if all_rejections else "Rejections: none.")
    for r in all_rejections:
        print(f"- {r}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
