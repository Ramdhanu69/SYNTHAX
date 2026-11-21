"""Scores and significance tests for the Phase 5 comparison (numpy only)."""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion (95% by default)."""
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def reality_gap(success_d: float, success_hrp: float) -> float | None:
    """(D - HRP) / D; None when the success rate in D is 0."""
    return None if success_d == 0 else (success_d - success_hrp) / success_d


def extrapolation_auc(ks: list[float], rates: list[float]) -> float:
    """Trapezoid area under the success curve, divided by the ``k`` span (so 0 to 1)."""
    ks, rates = np.asarray(ks, dtype=float), np.asarray(rates, dtype=float)
    return float(np.sum((rates[1:] + rates[:-1]) / 2 * np.diff(ks)) / (ks[-1] - ks[0]))


def mann_whitney_u(b: list[float], a: list[float]) -> float:
    """Number of (b, a) pairs with b > a, ties counting one half."""
    return sum(1.0 if x > y else 0.5 if x == y else 0.0 for x in b for y in a)


def permutation_p(a: list[float], b: list[float]) -> float:
    """Exact one-sided p that B is better (larger) than A: share of all label splits with U at least the observed U."""
    pooled = list(a) + list(b)
    observed = mann_whitney_u(b, a)
    count = total = 0
    for idx in combinations(range(len(pooled)), len(b)):
        chosen = set(idx)
        bb = [pooled[i] for i in idx]
        aa = [pooled[i] for i in range(len(pooled)) if i not in chosen]
        count += mann_whitney_u(bb, aa) >= observed - 1e-9
        total += 1
    return count / total


def cliffs_delta(a: list[float], b: list[float]) -> float:
    """P(B > A) - P(B < A) over all pairs; positive means B tends to be larger."""
    more = sum(x > y for x in b for y in a)
    less = sum(x < y for x in b for y in a)
    return (more - less) / (len(a) * len(b))


def _boot_means(x: list[float], rng: np.random.Generator, n: int) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    return x[rng.integers(0, len(x), (n, len(x)))].mean(axis=1)


def bootstrap_mean_ci(x: list[float], n: int = 10_000, seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap 95% interval of the mean."""
    lo, hi = np.percentile(_boot_means(x, np.random.default_rng(seed), n), [2.5, 97.5])
    return float(lo), float(hi)


def bootstrap_diff_ci(a: list[float], b: list[float], n: int = 10_000, seed: int = 0) -> tuple[float, float]:
    """Percentile bootstrap 95% interval of mean(B) - mean(A), each group resampled on its own."""
    rng = np.random.default_rng(seed)
    diff = _boot_means(b, rng, n) - _boot_means(a, rng, n)
    lo, hi = np.percentile(diff, [2.5, 97.5])
    return float(lo), float(hi)
