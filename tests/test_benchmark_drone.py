"""scripts/benchmark_drone.py: a tiny run of the single env and of two SubprocVecEnv workers."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import benchmark_drone  # noqa: E402


def test_single_env_rate(capsys):
    results = benchmark_drone.main(["--steps", "200", "--workers"])
    assert list(results) == ["1 env"] and results["1 env"] > 0
    assert "env steps/s" in capsys.readouterr().out


def test_vector_env_rate():
    pytest.importorskip("stable_baselines3")
    assert benchmark_drone.measure_vec(2, 50, 0) > 0
