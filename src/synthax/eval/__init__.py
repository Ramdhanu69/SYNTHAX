"""Phase 5 evaluation: worlds, scores, significance tests and the report card (torch-free)."""

from .report import build_report, model_metrics, primary_sentence, render
from .stats import (
    bootstrap_diff_ci,
    bootstrap_mean_ci,
    cliffs_delta,
    extrapolation_auc,
    mann_whitney_u,
    permutation_p,
    reality_gap,
    wilson,
)
from .worlds import CURVE_K, CURVE_SOURCE, HRP_EFFECTS, WORLDS, settings, world_config

__all__ = [
    "CURVE_K",
    "CURVE_SOURCE",
    "HRP_EFFECTS",
    "WORLDS",
    "bootstrap_diff_ci",
    "bootstrap_mean_ci",
    "build_report",
    "cliffs_delta",
    "extrapolation_auc",
    "mann_whitney_u",
    "model_metrics",
    "permutation_p",
    "primary_sentence",
    "reality_gap",
    "render",
    "settings",
    "wilson",
    "world_config",
]
