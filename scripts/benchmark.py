"""Measure headless physics throughput on the reference scene.

Success criterion 1 (roadmap, Phase 1): at least 1,000 physics steps per second
on a standard laptop CPU. Run from the repository root:

    python scripts/benchmark.py --steps 20000
"""

from __future__ import annotations

import argparse
import platform
import time

from synthax.engine import World, generate_level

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    print(f"Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print(f"Steps per run: {args.steps}, level seed: {args.seed}")
    for beams in (0, 16):
        label = "physics only" if beams == 0 else f"physics + {beams}-beam raycast"
        rate = measure(args.steps, beams, args.seed)
        print(f"{label:<32} {rate:>10,.0f} steps/s")


if __name__ == "__main__":
    main()
