"""Per-episode parameter sets and the sampler that draws them."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .guard import check
from .registry import ParamSpec

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DomainParams:
    """One value per registry entry. Field names must equal registry names. All are applied by the environment."""

    mass: float
    lateral_friction: float
    wheel_radius: float
    command_delay_steps: int
    backlash: float
    lidar_noise_std: float
    lidar_dropout: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RandomizationConfig:
    """``scale_k`` scales the registry ranges; ``max_redraws`` caps validity-guard redraws.

    ``probe`` adds the guard's physics probe (about 2 s simulated) to every draw.
    """

    scale_k: float = 1.0
    max_redraws: int = 20
    probe: bool = False


_FIELDS = set(DomainParams.__dataclass_fields__)


class ParamSampler:
    """Draws one ``DomainParams`` per call from ``rng``, in registry order."""

    def __init__(self, registry: tuple[ParamSpec, ...], rng: np.random.Generator) -> None:
        names = [spec.name for spec in registry]
        if len(names) != len(set(names)) or set(names) != _FIELDS:
            raise ValueError(f"registry names must be exactly {sorted(_FIELDS)}, got {sorted(names)}")
        self.registry = registry
        self.rng = rng

    def sample(self, k: float = 1.0) -> DomainParams:
        return DomainParams(**{spec.name: spec.sample(self.rng, k) for spec in self.registry})

    def sample_valid(self, k: float = 1.0, max_redraws: int = 20, probe: bool = False) -> tuple[DomainParams, int]:
        """Draw until the validity guard accepts; return the parameters and the number of rejected draws.

        Each rejection is logged as a warning with its reason and parameters.
        Raises ``RuntimeError`` when the first draw and ``max_redraws`` redraws are all rejected.
        """
        for rejections in range(max_redraws + 1):
            params = self.sample(k)
            ok, reason = check(params, probe)
            if ok:
                return params, rejections
            logger.warning("rejected domain parameters (%s): %s", reason, params.to_dict())
        raise RuntimeError(f"no valid domain parameters after {max_redraws} redraws; last: {reason}")

    def nominal(self) -> DomainParams:
        return DomainParams(**{spec.name: spec.nominal for spec in self.registry})
