"""With randomization off, the environment must behave exactly as it did at the end of Phase 2."""

import hashlib
import json
import platform
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import pytest

from synthax.env import EnvConfig, SynthaxEnv
from synthax.randomization import RandomizationConfig

GOLDEN = Path(__file__).with_name("golden_phase2.json")
PHASE2_INFO_KEYS = ("level_seed", "success", "collided", "distance_to_goal", "episode_steps")


def trace_hash(seed: int, steps: int = 300, config: EnvConfig | None = None) -> str:
    """SHA-256 over observation, reward and Phase 2 info of a random-action rollout.

    The episode is reset (without a seed) whenever it ends, so the level sequence is covered too.
    """
    env = SynthaxEnv(config)
    try:
        rng = np.random.default_rng(seed)
        h = hashlib.sha256()

        def feed(obs, reward, info):
            h.update(np.asarray(obs, dtype=np.float32).tobytes())
            h.update(np.float64(reward).tobytes())
            h.update(json.dumps({k: info[k] for k in PHASE2_INFO_KEYS}, sort_keys=True).encode())

        obs, info = env.reset(seed=seed)
        feed(obs, 0.0, info)
        for _ in range(steps):
            action = rng.uniform(-1.0, 1.0, size=2).astype(np.float32)
            obs, reward, terminated, truncated, info = env.step(action)
            feed(obs, reward, info)
            if terminated or truncated:
                obs, info = env.reset()
                feed(obs, 0.0, info)
        return h.hexdigest()
    finally:
        env.close()


def current_fingerprint() -> dict:
    try:
        pybullet_version = version("pybullet")
    except PackageNotFoundError:
        pybullet_version = None
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        "numpy": np.__version__,
        "pybullet": pybullet_version,
    }


@pytest.mark.parametrize("seed", range(5))
def test_matches_phase2_golden(seed):
    # Wall contacts amplify float rounding differences, so the hashes only hold on the
    # platform that recorded them.
    golden = json.loads(GOLDEN.read_text())
    recorded, current = golden["fingerprint"], current_fingerprint()
    if recorded != current:
        pytest.skip(f"golden hashes were recorded on {recorded}, this machine is {current}")
    assert trace_hash(seed) == golden[str(seed)]


def test_off_is_deterministic_and_scale_zero_matches_off():
    off = trace_hash(0)
    assert trace_hash(0) == off
    assert trace_hash(0, config=EnvConfig(randomization=RandomizationConfig(scale_k=0.0))) == off
