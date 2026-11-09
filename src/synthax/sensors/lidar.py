"""LiDAR corruption: Gaussian range noise and random beam dropout."""

from __future__ import annotations

import numpy as np


def corrupt_lidar(
    distances: np.ndarray, max_range: float, noise_std: float, dropout: float, rng: np.random.Generator
) -> np.ndarray:
    """Return a corrupted copy of ``distances`` (metres); the input is not modified.

    Noise comes first (Gaussian, clipped to ``[0, max_range]``), then each beam is
    independently replaced by ``max_range`` with probability ``dropout``.
    """
    out = np.array(distances, dtype=float)
    if noise_std > 0.0:
        out = np.clip(out + rng.normal(0.0, noise_std, out.shape), 0.0, max_range)
    if dropout > 0.0:
        out[rng.random(out.shape) < dropout] = max_range
    return out
