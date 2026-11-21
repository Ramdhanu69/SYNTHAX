"""Hidden effects for the held-out reality proxy (HRP): wind and motor vibration.

Not in the randomization registry, so no training run can sample them. Off unless
``EnvConfig.hidden_effects`` is set.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HiddenEffects:
    """Strengths of the HRP effects (see ``docs/evaluation.md``).

    Wind force magnitude is ``wind_fraction * MAX_DRIVE_FORCE * (1 + gust_amplitude *
    sin(2 pi t / gust_period + phase))``; direction and phase are drawn per episode.
    ``vibration_std`` is the standard deviation of the Gaussian noise added to each
    normalized wheel command after backlash.
    """

    wind_fraction: float = 0.25
    gust_amplitude: float = 0.5
    gust_period: float = 5.0  # s
    vibration_std: float = 0.15
