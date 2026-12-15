"""Measure drone environment throughput: one environment in this process, then SubprocVecEnv workers.

    python scripts/benchmark_drone.py
    python scripts/benchmark_drone.py --steps 3000 --workers 4 5 6

Random actions on ``field_easy``; a random drone crashes within about 50 steps, so the cost of
resets (a new scene and a rebuilt PyBullet world) is included, as it is early in training. The
vector env rows need Stable-Baselines3 (the ``train`` extra) and count the steps of all workers.
"""

from __future__ import annotations

import argparse
import platform
import time
from functools import partial

import numpy as np

from synthax.drone.env import DroneEnv

SCENE = "field_easy"


def measure_env(steps: int, seed: int, scene: str = SCENE) -> float:
    """Environment steps per second of one ``DroneEnv`` with random actions, resets included."""
    env = DroneEnv(scene)
    rng = np.random.default_rng(seed)
    env.reset(seed=seed)
    for _ in range(100):  # warm-up
        env.step(rng.uniform(-1, 1, 4))
    env.reset(seed=seed)
    start = time.perf_counter()
    for _ in range(steps):
        _, _, terminated, truncated, _ = env.step(rng.uniform(-1, 1, 4))
        if terminated or truncated:
            env.reset()
    elapsed = time.perf_counter() - start
    env.close()
    return steps / elapsed


def _make(scene: str) -> DroneEnv:
    return DroneEnv(scene)


def measure_vec(workers: int, steps_per_worker: int, seed: int, scene: str = SCENE) -> float:
    """Total environment steps per second of ``workers`` SubprocVecEnv workers (auto-reset included)."""
    from stable_baselines3.common.vec_env import SubprocVecEnv

    vec = SubprocVecEnv([partial(_make, scene) for _ in range(workers)], start_method="spawn")
    try:
        vec.seed(seed)
        vec.reset()
        rng = np.random.default_rng(seed)
        for _ in range(20):  # warm-up
            vec.step(rng.uniform(-1, 1, (workers, 4)).astype(np.float32))
        start = time.perf_counter()
        for _ in range(steps_per_worker):
            vec.step(rng.uniform(-1, 1, (workers, 4)).astype(np.float32))
        elapsed = time.perf_counter() - start
    finally:
        vec.close()
    return workers * steps_per_worker / elapsed


def main(argv: list[str] | None = None) -> dict[str, float]:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--steps", type=int, default=3000, help="steps of the single env and of each worker")
    parser.add_argument("--workers", type=int, nargs="*", default=[4, 5, 6])
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)

    print(f"Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print(f"Scene {SCENE}, random actions, {args.steps} steps per environment")
    results = {"1 env": measure_env(args.steps, args.seed)}
    print(f"{'1 env (this process)':<28} {results['1 env']:>8,.0f} env steps/s")
    for n in args.workers:
        rate = measure_vec(n, args.steps, args.seed)
        results[f"{n} workers"] = rate
        print(f"{f'{n} SubprocVecEnv workers':<28} {rate:>8,.0f} env steps/s")
    return results


if __name__ == "__main__":
    main()
