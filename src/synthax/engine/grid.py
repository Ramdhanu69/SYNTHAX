"""Occupancy grid and path search over a ``Level``.

Shared by the level generator (solvability check) and the oracle planner, so
both agree on what "a route exists" means.

Cell ``(i, j)`` covers x in ``[-half + i*res, -half + (i+1)*res)`` and likewise
for y, where ``half`` is half the arena size. Walls are inflated by the robot's
circumscribed radius plus a margin, so a free cell centre is a position where
the robot body cannot touch anything.
"""

from __future__ import annotations

import heapq
import math
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # levels.py imports this module, so avoid a runtime cycle
    from .levels import Level

ROBOT_RADIUS = 0.25  # circumscribed radius of the 0.4 x 0.3 m robot: hypot(0.2, 0.15)
SAFETY_MARGIN = 0.05
GRID_RESOLUTION = 0.1  # metres per cell

Cell = tuple[int, int]

_NEIGHBOURS = tuple(
    (di, dj, math.hypot(di, dj))
    for di in (-1, 0, 1)
    for dj in (-1, 0, 1)
    if (di, dj) != (0, 0)
)


def cell_centres(arena_size: float, resolution: float = GRID_RESOLUTION) -> np.ndarray:
    """1-D array of cell-centre coordinates along one axis."""
    n = round(arena_size / resolution)
    return -arena_size / 2.0 + (np.arange(n) + 0.5) * resolution


def occupancy_grid(
    level: Level,
    resolution: float = GRID_RESOLUTION,
    inflation: float = ROBOT_RADIUS + SAFETY_MARGIN,
) -> np.ndarray:
    """Boolean grid indexed ``[i, j]`` (x, y); True where the robot cannot be."""
    centres = cell_centres(level.arena_size, resolution)
    xs, ys = np.meshgrid(centres, centres, indexing="ij")
    blocked = np.zeros(xs.shape, dtype=bool)
    for box in level.walls:
        dx = np.maximum(np.abs(xs - box.cx) - box.hx, 0.0)
        dy = np.maximum(np.abs(ys - box.cy) - box.hy, 0.0)
        blocked |= np.hypot(dx, dy) < inflation
    return blocked


def world_to_cell(x: float, y: float, arena_size: float, resolution: float = GRID_RESOLUTION) -> Cell:
    half = arena_size / 2.0
    return int((x + half) // resolution), int((y + half) // resolution)


def cell_to_world(cell: Cell, arena_size: float, resolution: float = GRID_RESOLUTION) -> tuple[float, float]:
    half = arena_size / 2.0
    return -half + (cell[0] + 0.5) * resolution, -half + (cell[1] + 0.5) * resolution


def find_path(blocked: np.ndarray, start: Cell, goal: Cell) -> list[Cell] | None:
    """A* over an 8-connected grid. Returns cells from start to goal, or None.

    Diagonal moves are refused when either adjacent orthogonal cell is blocked,
    so the path never cuts a wall corner.
    """
    n_i, n_j = blocked.shape

    def free(c: Cell) -> bool:
        return 0 <= c[0] < n_i and 0 <= c[1] < n_j and not blocked[c]

    if not (free(start) and free(goal)):
        return None

    def heuristic(c: Cell) -> float:
        return math.hypot(c[0] - goal[0], c[1] - goal[1])

    best = {start: 0.0}
    parent: dict[Cell, Cell] = {}
    queue = [(heuristic(start), start)]
    while queue:
        _, cell = heapq.heappop(queue)
        if cell == goal:
            path = [cell]
            while cell in parent:
                cell = parent[cell]
                path.append(cell)
            return path[::-1]
        cost = best[cell]
        for di, dj, step in _NEIGHBOURS:
            nxt = (cell[0] + di, cell[1] + dj)
            if not free(nxt):
                continue
            if di and dj and not (free((cell[0] + di, cell[1])) and free((cell[0], cell[1] + dj))):
                continue
            new_cost = cost + step
            if new_cost < best.get(nxt, math.inf):
                best[nxt] = new_cost
                parent[nxt] = cell
                heapq.heappush(queue, (new_cost + heuristic(nxt), nxt))
    return None


def plan_level(level: Level) -> list[Cell] | None:
    """Route from the level's start to its goal on the inflated grid, or None."""
    blocked = occupancy_grid(level)
    start = world_to_cell(level.start.x, level.start.y, level.arena_size)
    goal = world_to_cell(*level.goal, level.arena_size)
    return find_path(blocked, start, goal)
