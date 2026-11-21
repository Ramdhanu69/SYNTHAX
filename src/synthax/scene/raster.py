"""Occupancy grid and route planning for any rectangular scene.

Same conventions and defaults as ``synthax.engine.grid``: cell ``(i, j)`` covers
x in ``[x0 + i*res, x0 + (i+1)*res)`` and likewise for y, obstacles are inflated by
the robot's circumscribed radius plus a margin, and a free cell centre is a position
where the robot body cannot touch anything. For an axis-aligned box the arithmetic is
the same as the engine's, so a scene made from a level gives an equal array.

Imports the engine's grid search (and so, through ``synthax.engine``, PyBullet).
"""

from __future__ import annotations

import numpy as np

from synthax.engine.grid import GRID_RESOLUTION, ROBOT_RADIUS, SAFETY_MARGIN, Cell, find_path

from .schema import Bounds, Scene

DEFAULT_INFLATION = ROBOT_RADIUS + SAFETY_MARGIN


def grid_shape(bounds: Bounds, resolution: float = GRID_RESOLUTION) -> tuple[int, int]:
    return (
        round((bounds.max[0] - bounds.min[0]) / resolution),
        round((bounds.max[1] - bounds.min[1]) / resolution),
    )


def occupancy_grid(
    scene: Scene,
    resolution: float = GRID_RESOLUTION,
    inflation: float = DEFAULT_INFLATION,
) -> np.ndarray:
    """Boolean grid indexed ``[i, j]`` (x, y); True where the robot cannot be.

    Boundary walls count when ``bounds.walls`` is true.
    """
    n_i, n_j = grid_shape(scene.bounds, resolution)
    xs, ys = np.meshgrid(
        scene.bounds.min[0] + (np.arange(n_i) + 0.5) * resolution,
        scene.bounds.min[1] + (np.arange(n_j) + 0.5) * resolution,
        indexing="ij",
    )
    blocked = np.zeros(xs.shape, dtype=bool)
    for o in scene.static_obstacles():
        px, py = xs - o.center[0], ys - o.center[1]
        if o.shape == "cylinder":
            blocked |= np.maximum(np.hypot(px, py) - o.radius, 0.0) < inflation  # type: ignore[operator]
            continue
        c, s = np.cos(o.yaw), np.sin(o.yaw)
        lx, ly = c * px + s * py, -s * px + c * py  # the box frame
        dx = np.maximum(np.abs(lx) - o.half_extents[0], 0.0)  # type: ignore[index]
        dy = np.maximum(np.abs(ly) - o.half_extents[1], 0.0)  # type: ignore[index]
        blocked |= np.hypot(dx, dy) < inflation
    return blocked


def world_to_cell(x: float, y: float, bounds: Bounds, resolution: float = GRID_RESOLUTION) -> Cell:
    return int((x - bounds.min[0]) // resolution), int((y - bounds.min[1]) // resolution)


def cell_to_world(cell: Cell, bounds: Bounds, resolution: float = GRID_RESOLUTION) -> tuple[float, float]:
    return (
        bounds.min[0] + (cell[0] + 0.5) * resolution,
        bounds.min[1] + (cell[1] + 0.5) * resolution,
    )


def plan_route(
    scene: Scene,
    start: tuple[float, float],
    goal: tuple[float, float],
    inflation: float = DEFAULT_INFLATION,
    resolution: float = GRID_RESOLUTION,
) -> list[Cell] | None:
    """A* route between two world points as grid cells, or None when there is none."""
    blocked = occupancy_grid(scene, resolution, inflation)
    return find_path(
        blocked,
        world_to_cell(*start, scene.bounds, resolution),
        world_to_cell(*goal, scene.bounds, resolution),
    )
