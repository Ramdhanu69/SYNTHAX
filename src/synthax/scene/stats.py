"""Summary statistics for a ``Scene``."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .schema import Obstacle, Scene


@dataclass(frozen=True)
class SceneStats:
    """Counts, bounding box, areas, and obstacle density for a scene."""

    counts: dict[str, int]
    bounding_box: tuple[tuple[float, float], tuple[float, float]]
    total_area: float
    obstacle_area: float
    free_area: float
    obstacle_density: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "counts": dict(self.counts),
            "bounding_box": [list(self.bounding_box[0]), list(self.bounding_box[1])],
            "total_area": self.total_area,
            "obstacle_area": self.obstacle_area,
            "free_area": self.free_area,
            "obstacle_density": self.obstacle_density,
        }


def _obstacle_area(obstacle: Obstacle) -> float:
    if obstacle.shape == "cylinder":
        assert obstacle.radius is not None
        return math.pi * obstacle.radius * obstacle.radius
    assert obstacle.half_extents is not None
    return 4.0 * obstacle.half_extents[0] * obstacle.half_extents[1]


def scene_stats(scene: Scene) -> SceneStats:
    """Compute object counts, free area, bounding box, and obstacle density."""
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    total_area = max(0.0, (x1 - x0) * (y1 - y0))

    boxes = sum(1 for o in scene.obstacles if o.shape == "box")
    cylinders = sum(1 for o in scene.obstacles if o.shape == "cylinder")
    counts = {
        "obstacles": len(scene.obstacles),
        "boxes": boxes,
        "cylinders": cylinders,
        "actors": len(scene.actors),
        "paths": len(scene.paths),
        "boundary_walls": len(scene.boundary_walls()),
    }

    obstacle_area = sum(_obstacle_area(o) for o in scene.obstacles)
    free_area = max(0.0, total_area - obstacle_area)
    density = (obstacle_area / total_area) if total_area > 0.0 else 0.0

    return SceneStats(
        counts=counts,
        bounding_box=((x0, y0), (x1, y1)),
        total_area=total_area,
        obstacle_area=obstacle_area,
        free_area=free_area,
        obstacle_density=density,
    )
