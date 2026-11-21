"""Phase 5 evaluation worlds D, R, E, HRP and the extrapolation curve, as env settings."""

from __future__ import annotations

from ..actuators import HiddenEffects
from ..env import EnvConfig
from ..randomization import RandomizationConfig

WORLDS = ("D", "R", "E", "HRP")
CURVE_K = (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
# Curve points that coincide with a world reuse that world's episodes on the curve levels.
CURVE_SOURCE = {0.0: "D", 0.5: "k=0.5", 1.0: "R", 1.5: "k=1.5", 2.0: "k=2.0", 2.5: "k=2.5", 3.0: "E"}
HRP_EFFECTS = HiddenEffects()


def world_config(setting: str) -> EnvConfig:
    """``EnvConfig`` for a world name or a curve point named ``k=<value>``."""
    if setting == "D":
        return EnvConfig()
    if setting == "R":
        return EnvConfig(randomization=RandomizationConfig(scale_k=1.0))
    if setting == "E":
        return EnvConfig(randomization=RandomizationConfig(scale_k=3.0))
    if setting == "HRP":
        return EnvConfig(hidden_effects=HRP_EFFECTS)
    if setting.startswith("k="):
        return EnvConfig(randomization=RandomizationConfig(scale_k=float(setting[2:])))
    raise ValueError(f"unknown world {setting!r}")


def settings(levels: range, curve_levels: range) -> list[tuple[str, range]]:
    """Every (setting, level range) to run: the four worlds on ``levels``, the extra curve points on ``curve_levels``."""
    extra = [s for s in CURVE_SOURCE.values() if s not in WORLDS]
    return [(w, levels) for w in WORLDS] + [(s, curve_levels) for s in extra]
