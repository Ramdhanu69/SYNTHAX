"""The ``Vehicle`` interface and the registry that builds vehicles from scene specs."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any, ClassVar

import pybullet as p

from synthax.engine.geometry import Pose2D
from synthax.scene.schema import VEHICLE_TYPES, VehicleSpec


class Vehicle(ABC):
    """One vehicle body in a PyBullet client.

    A subclass sets ``type_name``, ``action_dim`` (length of the environment's
    normalized action) and ``half_extents`` (x, y, z in metres), and implements
    ``spawn``, ``actuate`` and ``params``.
    """

    type_name: ClassVar[str]
    action_dim: ClassVar[int]
    half_extents: ClassVar[tuple[float, float, float]]

    def __init__(self) -> None:
        self.cid: int | None = None
        self.body: int | None = None

    @property
    @abstractmethod
    def params(self) -> Any:
        """The vehicle's own physical parameters."""

    @abstractmethod
    def spawn(self, cid: int, pose: Pose2D) -> int:
        """Create the body in client ``cid`` at ``pose``; set and return ``self.body``."""

    @abstractmethod
    def actuate(self, command: Sequence[float], timestep: float, gravity: float) -> None:
        """Apply one physical command for the next physics step; call once per step."""

    def pose(self) -> Pose2D:
        position, orientation = p.getBasePositionAndOrientation(self.body, physicsClientId=self.cid)
        yaw = p.getEulerFromQuaternion(orientation)[2]
        return Pose2D(x=position[0], y=position[1], yaw=yaw)

    def velocity(self) -> tuple[float, float]:
        """Forward speed (m/s) and yaw rate (rad/s), as ``World.robot_velocity`` computes them."""
        linear, angular = p.getBaseVelocity(self.body, physicsClientId=self.cid)
        yaw = self.pose().yaw
        return linear[0] * math.cos(yaw) + linear[1] * math.sin(yaw), angular[2]


_REGISTRY: dict[str, type[Vehicle]] = {}


def register_vehicle(cls: type[Vehicle]) -> type[Vehicle]:
    """Make ``cls`` buildable by ``make_vehicle`` under ``cls.type_name``."""
    _REGISTRY[cls.type_name] = cls
    return cls


def make_vehicle(spec: VehicleSpec, **overrides: Any) -> Vehicle:
    """Build the vehicle a spec names; ``overrides`` replace entries of ``spec.params``."""
    cls = _REGISTRY.get(spec.type)
    if cls is None:
        if spec.type in VEHICLE_TYPES:
            raise NotImplementedError(f"vehicle type {spec.type!r} is not implemented yet")
        raise ValueError(f"unknown vehicle type {spec.type!r}; known: {list(VEHICLE_TYPES)}")
    return cls({**spec.params, **overrides})  # type: ignore[call-arg]
