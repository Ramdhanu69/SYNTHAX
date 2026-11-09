"""Parameter registry: what may change per episode, and within which bounds."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class ParamSpec:
    """One randomized parameter.

    ``[low, high]`` is the training range, ``[hard_min, hard_max]`` the limits that
    no sampling range may leave. ``range_at(k)`` scales the training range around
    ``nominal``.
    """

    name: str
    unit: str
    nominal: float
    low: float
    high: float
    hard_min: float
    hard_max: float
    dist: Literal["uniform", "loguniform"]
    kind: Literal["float", "int"]

    def __post_init__(self) -> None:
        if not self.hard_min <= self.low <= self.nominal <= self.high <= self.hard_max:
            raise ValueError(f"{self.name}: need hard_min <= low <= nominal <= high <= hard_max")
        if self.dist not in ("uniform", "loguniform"):
            raise ValueError(f"{self.name}: dist must be 'uniform' or 'loguniform'")
        if self.kind not in ("float", "int"):
            raise ValueError(f"{self.name}: kind must be 'float' or 'int'")
        if self.dist == "loguniform" and self.hard_min <= 0.0:
            raise ValueError(f"{self.name}: a loguniform parameter needs hard_min > 0")
        if self.kind == "int":
            if self.dist != "uniform":
                raise ValueError(f"{self.name}: an int parameter must be uniform")
            if any(v != int(v) for v in (self.nominal, self.low, self.high, self.hard_min, self.hard_max)):
                raise ValueError(f"{self.name}: an int parameter needs whole-number bounds")

    def range_at(self, k: float) -> tuple[float, float]:
        """Sampling range at scale ``k``.

        ``k = 0`` is the nominal value only, ``k = 1`` is ``[low, high]``, and other
        values scale the distance from nominal in proportion (in log space for
        loguniform), then clip to the hard limits. Int ranges round outward.
        """
        if k < 0.0:
            raise ValueError("k must be non-negative")
        if k == 0.0:
            return self.nominal, self.nominal
        if k == 1.0:
            return self.low, self.high
        if self.dist == "loguniform":
            n = math.log(self.nominal)
            lo = math.exp(n + k * (math.log(self.low) - n))
            hi = math.exp(n + k * (math.log(self.high) - n))
        else:
            lo = self.nominal + k * (self.low - self.nominal)
            hi = self.nominal + k * (self.high - self.nominal)
        lo, hi = max(lo, self.hard_min), min(hi, self.hard_max)
        if self.kind == "int":
            # The tolerance stops float error from rounding a whole number outward.
            lo = max(math.floor(lo + 1e-9), self.hard_min)
            hi = min(math.ceil(hi - 1e-9), self.hard_max)
        return lo, hi

    def sample(self, rng: np.random.Generator, k: float = 1.0) -> float | int:
        """Draw one value from ``range_at(k)``. Always consumes the same amount of the stream."""
        lo, hi = self.range_at(k)
        if self.kind == "int":
            return int(rng.integers(int(lo), int(hi) + 1))
        if self.dist == "loguniform":
            value = float(np.exp(rng.uniform(math.log(lo), math.log(hi))))
        else:
            value = float(rng.uniform(lo, hi))
        return min(max(value, lo), hi)  # exp() can round just outside the range


def default_registry() -> tuple[ParamSpec, ...]:
    """The proposed starting values. Edit the table here and nowhere else."""
    return (
        # Mass spans a light payload-free robot to a loaded one; log scale because the effect is a ratio.
        ParamSpec("mass", "kg", 1.0, 0.5, 2.0, 0.2, 5.0, "loguniform", "float"),
        # Tyre grip from slippery floor to good traction; limits are the range the stability sweep validated.
        ParamSpec("lateral_friction", "-", 0.8, 0.4, 1.2, 0.1, 1.5, "uniform", "float"),
        # Wheel wear and manufacturing spread, about 10% either side of nominal.
        ParamSpec("wheel_radius", "m", 0.05, 0.045, 0.055, 0.04, 0.06, "uniform", "float"),
        # Motor-driver and bus latency of up to two control steps (66.7 ms).
        ParamSpec("command_delay_steps", "control steps (33.3 ms)", 0, 0, 2, 0, 4, "uniform", "int"),
        # Gear play: dead zone before the wheel follows a reversed command.
        ParamSpec("backlash", "normalized wheel command", 0.0, 0.0, 0.06, 0.0, 0.15, "uniform", "float"),
        # Range-sensor noise of a few centimetres.
        ParamSpec("lidar_noise_std", "m", 0.0, 0.0, 0.05, 0.0, 0.15, "uniform", "float"),
        # Missed returns on dark or angled surfaces.
        ParamSpec("lidar_dropout", "probability per beam", 0.0, 0.0, 0.10, 0.0, 0.30, "uniform", "float"),
    )
