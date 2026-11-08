"""Plain geometry types shared by the engine, levels and sensors."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    """Axis-aligned rectangle on the ground plane.

    ``cx, cy`` is the centre; ``hx, hy`` are the half-extents along x and y.
    """

    cx: float
    cy: float
    hx: float
    hy: float

    def distance_from(self, x: float, y: float) -> float:
        """Shortest distance from a point to this box (0 if inside)."""
        dx = max(abs(x - self.cx) - self.hx, 0.0)
        dy = max(abs(y - self.cy) - self.hy, 0.0)
        return (dx * dx + dy * dy) ** 0.5


@dataclass(frozen=True)
class Pose2D:
    """Planar pose: position in metres and heading in radians."""

    x: float
    y: float
    yaw: float
