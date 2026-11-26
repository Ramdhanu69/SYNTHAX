"""Fingerprint the junction environment: one SHA-256 over every step of a fixed set of oracle episodes.

    python scripts/junction_fingerprint.py

Runs JunctionOracle through JunctionEnv on level seeds 40000 to 40009 (environment seed =
level seed) at traffic levels 0, 1, 2 and 3 with nominal parameters, then the same seeds at
level 2 with randomization on (registry at k = 1). The observation bytes, reward and info of
the reset and of every step go into the digest, so a change that keeps the digest kept these
episodes bit-identical. Also prints control steps per second per run (oracle included).
"""

from __future__ import annotations

import hashlib
import platform
import time
from importlib.metadata import version

from synthax.randomization import RandomizationConfig
from synthax.sim.car_env import junction_config
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.junction_oracle import JunctionOracle

SEEDS = range(40000, 40010)
RUNS = [(level, None) for level in (0, 1, 2, 3)] + [(2, 1.0)]  # (traffic level, randomization k)


def _feed(digest: "hashlib._Hash", obs, reward, info) -> None:  # type: ignore[no-untyped-def]
    digest.update(obs.tobytes())
    digest.update(repr(reward).encode())
    digest.update(repr(sorted(info.items())).encode())


def main() -> None:
    digest = hashlib.sha256()
    total = 0
    print("level  randomization  steps  seconds  steps/s")
    for level, k in RUNS:
        env = JunctionEnv(level, config=junction_config(randomization=None if k is None else RandomizationConfig(scale_k=k)))
        steps, start = 0, time.perf_counter()
        for seed in SEEDS:
            obs, info = env.reset(seed=seed, options={"level_seed": seed})
            _feed(digest, obs, None, info)
            oracle = JunctionOracle(env)
            done = False
            while not done:
                obs, reward, terminated, truncated, info = env.step(oracle(obs))
                _feed(digest, obs, reward, info)
                steps += 1
                done = terminated or truncated
        seconds = time.perf_counter() - start
        env.close()
        total += steps
        label = "off" if k is None else f"k = {k:g}"
        print(f"{level:5}  {label:13}  {steps:5}  {seconds:7.2f}  {steps / seconds:7.0f}")
    print(f"total steps {total}")
    print(f"sha256 {digest.hexdigest()}")
    packages = ", ".join(f"{name} {version(name)}" for name in ("numpy", "gymnasium", "pybullet"))
    print(f"platform {platform.platform()}, {platform.processor() or platform.machine()}, Python {platform.python_version()}, {packages}")


if __name__ == "__main__":
    main()
