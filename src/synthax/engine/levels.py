"""Seeded procedural level generation.

The same seed always produces the same level. Levels are plain data; the
``World`` turns them into physics bodies.
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np

from .geometry import Box, Pose2D
from .grid import plan_level

WALL_THICKNESS = 0.3
# Clearance kept between obstacles and the start/goal positions, in metres.
START_GOAL_CLEARANCE = 1.0
OBSTACLE_SPACING = 1.2
# Redraws allowed before ensure_solvable gives up on a seed.
MAX_SOLVABLE_REDRAWS = 100


@dataclass(frozen=True)
class Level:
    """A static arena: boundary walls, interior obstacles, start and goal."""

    seed: int
    arena_size: float
    walls: tuple[Box, ...]  # boundary walls first, then interior obstacles
    start: Pose2D
    goal: tuple[float, float]


def generate_level(
    seed: int,
    arena_size: float = 10.0,
    n_obstacles: int = 6,
    max_attempts: int = 200,
    ensure_solvable: bool = True,
) -> Level:
    """Generate a square arena with random box obstacles.

    Start is on the left edge and goal on the right edge. Obstacles are
    rejected if they sit too close to the start or goal. If the attempt budget
    runs out, the level has fewer than ``n_obstacles`` obstacles and a
    ``UserWarning`` is issued.

    With ``ensure_solvable`` the level is redrawn from the same seeded
    generator until the inflated occupancy grid has a route from start to
    goal, so a seed still maps to exactly one level. A level that is already
    solvable on the first draw is returned unchanged.
    """
    if arena_size < 4.0:
        raise ValueError("arena_size must be at least 4 metres")
    if n_obstacles < 0:
        raise ValueError("n_obstacles must be non-negative")

    rng = np.random.default_rng(seed)
    for _ in range(MAX_SOLVABLE_REDRAWS if ensure_solvable else 1):
        level = _draw_level(rng, seed, arena_size, n_obstacles, max_attempts)
        if not ensure_solvable or plan_level(level) is not None:
            placed = len(level.walls) - 4
            if placed < n_obstacles:
                warnings.warn(
                    f"only {placed} of {n_obstacles} obstacles fit in a {arena_size} m arena (seed {seed})",
                    stacklevel=2,
                )
            return level
    raise ValueError(
        f"no solvable level for seed {seed} after {MAX_SOLVABLE_REDRAWS} draws; "
        "reduce n_obstacles or enlarge arena_size"
    )


def _draw_level(
    rng: np.random.Generator, seed: int, arena_size: float, n_obstacles: int, max_attempts: int
) -> Level:
    half = arena_size / 2.0
    t = WALL_THICKNESS

    boundary = (
        Box(0.0, half + t / 2.0, half + t, t / 2.0),   # top
        Box(0.0, -half - t / 2.0, half + t, t / 2.0),  # bottom
        Box(half + t / 2.0, 0.0, t / 2.0, half + t),   # right
        Box(-half - t / 2.0, 0.0, t / 2.0, half + t),  # left
    )

    span = half - 1.5
    start = Pose2D(
        x=-half + 1.0,
        y=float(rng.uniform(-span, span)),
        yaw=float(rng.uniform(-math.pi / 8, math.pi / 8)),
    )
    goal = (half - 1.0, float(rng.uniform(-span, span)))

    obstacles: list[Box] = []
    attempts = 0
    while len(obstacles) < n_obstacles and attempts < max_attempts:
        attempts += 1
        hx = float(rng.uniform(0.3, 1.0))
        hy = float(rng.uniform(0.3, 1.0))
        cx = float(rng.uniform(-half + hx + 0.5, half - hx - 0.5))
        cy = float(rng.uniform(-half + hy + 0.5, half - hy - 0.5))
        candidate = Box(cx, cy, hx, hy)

        if candidate.distance_from(start.x, start.y) < START_GOAL_CLEARANCE:
            continue
        if candidate.distance_from(*goal) < START_GOAL_CLEARANCE:
            continue
        if any(math.hypot(cx - o.cx, cy - o.cy) < OBSTACLE_SPACING for o in obstacles):
            continue
        obstacles.append(candidate)

    return Level(
        seed=seed,
        arena_size=arena_size,
        walls=boundary + tuple(obstacles),
        start=start,
        goal=goal,
    )
