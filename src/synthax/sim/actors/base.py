"""The ``Actor`` interface: a scripted or policy-driven vehicle that shares the scene with the ego."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import ClassVar

import numpy as np

from synthax.engine.geometry import Pose2D
from synthax.env import EnvConfig
from synthax.scene.schema import ActorSpec, Scene

from ..scene_world import SceneWorld


class WorldView:
    """Read-only access to the world that an actor gets once per control step."""

    def __init__(self, world: SceneWorld, time: float) -> None:
        self._world = world
        self.time = time  # s since the episode started

    @property
    def scene(self) -> Scene:
        return self._world.scene  # type: ignore[return-value]

    def pose(self, vid: str) -> Pose2D:
        return self._world.pose(vid)

    def velocity(self, vid: str) -> tuple[float, float]:
        return self._world.velocity(vid)

    def half_extents(self, vid: str) -> tuple[float, float, float]:
        return self._world.vehicles[vid].half_extents

    def raycast(
        self, vid: str, num_beams: int, max_range: float, fov: float = 2.0 * math.pi
    ) -> tuple[np.ndarray, np.ndarray]:
        return self._world.raycast(vid, num_beams, max_range, fov)


class Actor(ABC):
    """One actor. ``reset`` once per episode, then ``act`` once per control step.

    ``act`` returns the physical command of the actor's vehicle (for a diffdrive:
    forward speed in m/s and yaw rate in rad/s), which the environment applies on
    every physics step of that control step. An actor that wants to leave the scene
    sets ``despawned``; the environment then despawns its body.
    """

    behavior_type: ClassVar[str]

    def __init__(self, config: EnvConfig) -> None:
        self.config = config
        self.spec: ActorSpec | None = None
        self.despawned = False

    @property
    def id(self) -> str:
        return self.spec.id  # type: ignore[union-attr]

    def reset(self, spec: ActorSpec, rng: np.random.Generator) -> None:
        """Start an episode. Any randomness must come from ``rng`` (the actor stream)."""
        self.spec = spec
        self.despawned = False

    @abstractmethod
    def act(self, view: WorldView) -> tuple[float, ...]:
        """The command for this control step."""


_REGISTRY: dict[str, type[Actor]] = {}


def register_actor(cls: type[Actor]) -> type[Actor]:
    """Make ``cls`` buildable by ``make_actor`` for behaviour type ``cls.behavior_type``."""
    _REGISTRY[cls.behavior_type] = cls
    return cls


def make_actor(spec: ActorSpec, config: EnvConfig) -> Actor:
    """The actor for a spec's behaviour type (not yet reset)."""
    cls = _REGISTRY.get(spec.behavior.type)
    if cls is None:
        raise ValueError(f"no actor implements behaviour {spec.behavior.type!r}")
    return cls(config)
