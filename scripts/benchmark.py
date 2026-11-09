"""Measure headless physics throughput on the reference scene.

Success criterion 1 (roadmap, Phase 1): at least 1,000 physics steps per second
on a standard laptop CPU. Run from the repository root:

    python scripts/benchmark.py --steps 20000
"""

from __future__ import annotations

import argparse
import platform
import time

import numpy as np

from synthax.engine import World, generate_level
from synthax.env import EnvConfig, SynthaxEnv
from synthax.randomization import RandomizationConfig

RESET_EVERY = 500  # steps; keeps the robot from getting stuck against walls


def measure(steps: int, beams: int, seed: int) -> float:
    level = generate_level(seed=seed)
    with World() as world:
        world.load(level)
        for _ in range(200):  # warm-up
            world.drive(0.5, 0.2)
            world.step()
        world.reset()

        start = time.perf_counter()
        for i in range(steps):
            if i and i % RESET_EVERY == 0:
                world.reset()
            world.drive(0.5, 0.2)
            world.step()
            if beams:
                world.raycast(num_beams=beams, max_range=6.0)
        elapsed = time.perf_counter() - start
    return steps / elapsed


def measure_env(env_steps: int, seed: int, config: EnvConfig) -> float:
    """Environment steps per second with random actions; resets on episode end (cost included)."""
    env = SynthaxEnv(config)
    rng = np.random.default_rng(seed)
    env.reset(seed=seed)
    for _ in range(100):  # warm-up
        env.step(rng.uniform(-1, 1, 2).astype(np.float32))
    env.reset(seed=seed)

    start = time.perf_counter()
    for _ in range(env_steps):
        _, _, terminated, truncated, _ = env.step(rng.uniform(-1, 1, 2).astype(np.float32))
        if terminated or truncated:
            env.reset()
    elapsed = time.perf_counter() - start
    env.close()
    return env_steps / elapsed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=20000)
    parser.add_argument("--env-steps", type=int, default=3000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    print(f"Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print(f"Steps per run: {args.steps}, level seed: {args.seed}")
    for beams in (0, 16):
        label = "physics only" if beams == 0 else f"physics + {beams}-beam raycast"
        rate = measure(args.steps, beams, args.seed)
        print(f"{label:<32} {rate:>10,.0f} steps/s")

    substeps = EnvConfig().substeps
    for label, config in (
        ("randomization off", EnvConfig()),
        ("randomization on (k = 1)", EnvConfig(randomization=RandomizationConfig())),
    ):
        env_rate = measure_env(args.env_steps, args.seed, config)
        print(f"{'environment, ' + label:<40} {env_rate:>10,.0f} env steps/s")
        print(f"{'  = physics steps':<40} {env_rate * substeps:>10,.0f} physics steps/s (x{substeps})")


if __name__ == "__main__":
    main()
