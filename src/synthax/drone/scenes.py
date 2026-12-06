"""Seeded drone scenes (an obstacle field and a tunnel), their validation, canonical hash and a coarse 3D grid.

A scene is a closed arena ``[0, sx] x [0, sy] x [0, sz]`` (m) with axis-aligned boxes. The drone starts at rest
on the floor; the goal is a point in the air. Box kinds: ``pillar`` and ``wall`` (obstacle field), ``tunnel``
(tunnel walls), ``ring`` and ``block`` (narrow passages inside the tunnel).
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass

import numpy as np

from .world import RADIUS, REST_Z, Box3

MAX_SIZE = (40.0, 20.0, 6.0)  # m
MAX_BOXES = 120
GOAL_RADIUS = 0.4  # m
TAKEOFF_Z = 1.0  # m, the grid's start point above the drone's resting spot
GRID = 0.25  # m, coarse grid cell
CORRIDOR = 1.0  # m, the obstacle field always leaves a free corridor wider than this
KINDS = ("pillar", "wall", "tunnel", "ring", "block")

FIELD_SIZE = (16.0, 8.0, 3.0)
FIELD_CORRIDOR_HALF = 0.8  # m; the generator keeps boxes this far from its corridor line
FIELD_MAX_TRIES = 80  # pillar and wall placement attempts at density 1
TUNNEL_LENGTH = 18.0
TUNNEL_WIDTH = 2.2  # m, inside
TUNNEL_HEIGHT = 2.4  # m, the arena ceiling is the tunnel roof
TUNNEL_SEGMENT = 2.0  # m
TUNNEL_MAX_OFFSET = 0.75  # m, centre line bend
TUNNEL_STEP = 0.25  # m, bend per segment; below the wall thickness so the walls stay closed
TUNNEL_WALL = 0.3  # m
PASSAGE = (1.1, 1.4)  # m, opening size range of rings and blocks


class DroneSceneError(ValueError):
    """A drone scene breaks a rule."""


@dataclass(frozen=True)
class DroneScene:
    kind: str  # "field" or "tunnel"
    seed: int
    size: tuple[float, float, float]
    start: tuple[float, float, float, float]  # x, y, z, yaw
    goal: tuple[float, float, float]
    goal_radius: float
    boxes: tuple[Box3, ...]


def validate(scene: DroneScene) -> DroneScene:
    """Return the scene, or raise ``DroneSceneError`` naming the first broken rule."""
    values = [*scene.size, *scene.start, *scene.goal, scene.goal_radius]
    for b in scene.boxes:
        values += [*b.center, *b.half, b.z0, b.z1]
    if not all(math.isfinite(v) for v in values):
        raise DroneSceneError("numbers must be finite")
    if any(not 0.0 < s <= m for s, m in zip(scene.size, MAX_SIZE)):
        raise DroneSceneError(f"arena size must be positive and at most {MAX_SIZE}")
    if len(scene.boxes) > MAX_BOXES:
        raise DroneSceneError(f"at most {MAX_BOXES} boxes")
    if not 0.1 <= scene.goal_radius <= 2.0:
        raise DroneSceneError("goal radius must be 0.1 to 2 m")
    sx, sy, sz = scene.size
    ids = set()
    for b in scene.boxes:
        if b.id in ids:
            raise DroneSceneError(f"duplicate box id {b.id!r}")
        ids.add(b.id)
        if b.kind not in KINDS:
            raise DroneSceneError(f"box {b.id}: unknown kind {b.kind!r}")
        if min(b.half) <= 0.0 or not 0.0 <= b.z0 < b.z1 <= sz:
            raise DroneSceneError(f"box {b.id}: sizes must be positive and inside the arena height")
        (cx, cy), (hx, hy) = b.center, b.half
        if cx - hx < -1e-9 or cx + hx > sx + 1e-9 or cy - hy < -1e-9 or cy + hy > sy + 1e-9:
            raise DroneSceneError(f"box {b.id}: outside the arena")
    for name, point in (("start", scene.start[:3]), ("goal", scene.goal)):
        x, y, z = point
        if not (RADIUS <= x <= sx - RADIUS and RADIUS <= y <= sy - RADIUS and REST_Z <= z <= sz - RADIUS):
            raise DroneSceneError(f"{name} is outside the arena")
        if any(_inside(b, (x, y, z), RADIUS) for b in scene.boxes):
            raise DroneSceneError(f"{name} is inside a box")
    return scene


def _inside(b: Box3, point: tuple[float, float, float], margin: float) -> bool:
    x, y, z = point
    return (
        abs(x - b.center[0]) < b.half[0] + margin
        and abs(y - b.center[1]) < b.half[1] + margin
        and b.z0 - margin < z < b.z1 + margin
    )


def to_dict(scene: DroneScene) -> dict:
    """Plain JSON-ready form, rounded to 0.1 mm so the canonical hash is stable."""

    def r(values):
        return [round(float(v), 4) for v in values]

    return {
        "kind": scene.kind,
        "seed": scene.seed,
        "size": r(scene.size),
        "start": r(scene.start),
        "goal": r(scene.goal),
        "goal_radius": round(scene.goal_radius, 4),
        "boxes": [
            {"id": b.id, "kind": b.kind, "center": r(b.center), "half": r(b.half), "z0": round(b.z0, 4), "z1": round(b.z1, 4)}
            for b in scene.boxes
        ],
    }


def scene_hash(scene: DroneScene) -> str:
    """SHA-256 of the canonical JSON (sorted keys, compact)."""
    text = json.dumps(to_dict(scene), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- coarse grid


def occupancy(scene: DroneScene, inflation: float, resolution: float = GRID) -> np.ndarray:
    """Blocked cells ``(nx, ny, nz)``: cell centres within ``inflation`` of a box, the floor, walls or ceiling.

    Cell ``(i, j, k)`` has its centre at ``((i + 0.5) r, (j + 0.5) r, (k + 0.5) r)``.
    """
    n = [max(1, int(round(s / resolution))) for s in scene.size]
    axes = [(np.arange(k) + 0.5) * resolution for k in n]
    blocked = np.zeros(n, dtype=bool)
    for axis, (centres, size) in enumerate(zip(axes, scene.size)):
        near = (centres < inflation) | (centres > size - inflation)
        index = [None, None, None]
        index[axis] = slice(None)
        blocked |= near[tuple(index)]
    for b in scene.boxes:
        lo = (b.center[0] - b.half[0], b.center[1] - b.half[1], b.z0)
        hi = (b.center[0] + b.half[0], b.center[1] + b.half[1], b.z1)
        ranges = []
        for centres, a, c in zip(axes, lo, hi):
            inside = np.nonzero((centres > a - inflation) & (centres < c + inflation))[0]
            ranges.append(slice(inside[0], inside[-1] + 1) if len(inside) else slice(0, 0))
        blocked[tuple(ranges)] = True
    return blocked


def cell_of(point: tuple[float, ...], shape: tuple[int, ...], resolution: float = GRID) -> tuple[int, int, int]:
    return tuple(int(min(max(math.floor(v / resolution), 0), n - 1)) for v, n in zip(point[:3], shape))  # type: ignore[return-value]


def takeoff_point(scene: DroneScene) -> tuple[float, float, float]:
    x, y = scene.start[:2]
    return (x, y, min(TAKEOFF_Z, scene.size[2] / 2.0))


def reachable(scene: DroneScene, inflation: float, resolution: float = GRID) -> bool:
    """Whether a body of radius ``inflation`` can move from above the start to the goal (6-connected cells)."""
    blocked = occupancy(scene, inflation, resolution)
    start = cell_of(takeoff_point(scene), blocked.shape, resolution)
    goal = cell_of(scene.goal, blocked.shape, resolution)
    if blocked[start] or blocked[goal]:
        return False
    free = ~blocked
    seen = np.zeros_like(blocked)
    seen[start] = True
    while not seen[goal]:
        grown = seen.copy()
        grown[1:] |= seen[:-1]
        grown[:-1] |= seen[1:]
        grown[:, 1:] |= seen[:, :-1]
        grown[:, :-1] |= seen[:, 1:]
        grown[:, :, 1:] |= seen[:, :, :-1]
        grown[:, :, :-1] |= seen[:, :, 1:]
        grown &= free
        if np.array_equal(grown, seen):
            return False
        seen = grown
    return True


# ------------------------------------------------------------------ generators


def _rect_distance(px, py, cx: float, cy: float, hx: float, hy: float):
    """Distance from points (scalars or arrays) to a rectangle."""
    return np.hypot(np.maximum(np.abs(px - cx) - hx, 0.0), np.maximum(np.abs(py - cy) - hy, 0.0))


def obstacle_field(seed: int, density: float) -> DroneScene:
    """Pillars of varied height and a few walls between a start and a goal at opposite ends.

    ``density`` in [0, 1] scales the number of placement attempts. Boxes keep ``FIELD_CORRIDOR_HALF`` from a
    seeded corridor line from start to goal, and a grid check confirms a corridor wider than ``CORRIDOR``.
    """
    if not 0.0 <= density <= 1.0:
        raise DroneSceneError("density must be 0 to 1")
    sx, sy, sz = FIELD_SIZE
    for attempt in range(20):
        rng = np.random.default_rng([seed, attempt])
        ys = rng.uniform(1.5, sy - 1.5, size=5)
        xs = np.linspace(1.0, sx - 1.0, 5)
        along = np.arange(1.0, sx - 0.99, 0.1)
        line = np.stack([along, np.interp(along, xs, ys)], 1)
        boxes: list[Box3] = []
        for _ in range(int(round(6 + density * (FIELD_MAX_TRIES - 6)))):
            if rng.random() < 0.8:
                half = (float(rng.uniform(0.15, 0.4)), float(rng.uniform(0.15, 0.4)))
                kind = "pillar"
            else:
                long, thin = float(rng.uniform(0.6, 1.5)), 0.1
                half = (long, thin) if rng.random() < 0.5 else (thin, long)
                kind = "wall"
            cx = float(rng.uniform(2.5, sx - 2.5))
            cy = float(rng.uniform(half[1], sy - half[1]))
            height = float(rng.choice([rng.uniform(0.6, 1.6), sz])) if kind == "pillar" else sz
            if _rect_distance(line[:, 0], line[:, 1], cx, cy, *half).min() < FIELD_CORRIDOR_HALF:
                continue
            if any(_rect_distance(cx, cy, *b.center, b.half[0] + half[0] + 0.2, b.half[1] + half[1] + 0.2) == 0.0 for b in boxes):
                continue
            boxes.append(Box3(f"{kind}{len(boxes)}", kind, (cx, cy), half, 0.0, height))
        scene = DroneScene(
            kind="field",
            seed=seed,
            size=FIELD_SIZE,
            start=(1.0, float(ys[0]), REST_Z, 0.0),
            goal=(sx - 1.0, float(ys[-1]), 1.0),
            goal_radius=GOAL_RADIUS,
            boxes=tuple(boxes),
        )
        if reachable(scene, CORRIDOR / 2.0):
            return validate(scene)
    raise DroneSceneError(f"no obstacle field with a free corridor for seed {seed}")


def tunnel(seed: int) -> DroneScene:
    """A straight or gently bending tunnel along x with a few narrow rings or blocks inside."""
    rng = np.random.default_rng(seed)
    n = int(TUNNEL_LENGTH / TUNNEL_SEGMENT)
    if rng.random() < 0.3:
        offsets = np.zeros(n)
    else:
        # Clipping a running sum keeps neighbouring segments within one step of each other.
        steps = np.r_[0.0, rng.choice([-TUNNEL_STEP, 0.0, TUNNEL_STEP], size=n - 1)]
        offsets = np.clip(np.cumsum(steps), -TUNNEL_MAX_OFFSET, TUNNEL_MAX_OFFSET)
    sy = TUNNEL_WIDTH + 2 * TUNNEL_MAX_OFFSET + 2 * TUNNEL_WALL
    sz = TUNNEL_HEIGHT
    mid = sy / 2.0
    w, t = TUNNEL_WIDTH / 2.0, TUNNEL_WALL / 2.0
    boxes: list[Box3] = []
    for i, off in enumerate(offsets):
        cx, cy = (i + 0.5) * TUNNEL_SEGMENT, mid + float(off)
        for side, y in (("l", cy + w + t), ("r", cy - w - t)):
            boxes.append(Box3(f"tunnel{i}{side}", "tunnel", (cx, float(y)), (TUNNEL_SEGMENT / 2.0, t), 0.0, sz))
    count = int(rng.integers(3, 5))
    segments = sorted(rng.choice(np.arange(2, n - 1), size=count, replace=False))
    for k, seg in enumerate(segments):
        cx, cy = (seg + 0.5) * TUNNEL_SEGMENT, mid + float(offsets[seg])
        y0, y1 = cy - w, cy + w
        ow, oh = (float(v) for v in rng.uniform(*PASSAGE, size=2))
        if rng.random() < 0.5:
            oy = float(rng.uniform(y0 + ow / 2 + 0.1, y1 - ow / 2 - 0.1))
            oz = float(rng.uniform(oh / 2 + 0.3, sz - oh / 2 - 0.3))
            a, b, lo, hi = oy - ow / 2, oy + ow / 2, oz - oh / 2, oz + oh / 2
            pieces = [
                ((y0 + a) / 2, (a - y0) / 2, 0.0, sz),
                ((b + y1) / 2, (y1 - b) / 2, 0.0, sz),
                (oy, ow / 2, 0.0, lo),
                (oy, ow / 2, hi, sz),
            ]
            for j, (py, hy, z0, z1) in enumerate(pieces):
                if hy > 1e-3 and z1 - z0 > 1e-3:
                    boxes.append(Box3(f"ring{k}_{j}", "ring", (cx, py), (0.075, hy), z0, z1))
        else:
            kind = rng.integers(3)
            if kind == 0:  # on the floor: fly over it
                boxes.append(Box3(f"block{k}", "block", (cx, cy), (0.3, w), 0.0, sz - oh))
            elif kind == 1:  # from the roof: fly under it
                boxes.append(Box3(f"block{k}", "block", (cx, cy), (0.3, w), oh + 0.3, sz))
            else:  # from one side: fly beside it
                side = 1.0 if rng.random() < 0.5 else -1.0
                hy = (2 * w - ow) / 2
                boxes.append(Box3(f"block{k}", "block", (cx, cy + side * (w - hy)), (0.3, hy), 0.0, sz))
    scene = DroneScene(
        kind="tunnel",
        seed=seed,
        size=(TUNNEL_LENGTH, sy, sz),
        start=(1.0, mid + float(offsets[0]), REST_Z, 0.0),
        goal=(TUNNEL_LENGTH - 1.0, mid + float(offsets[-1]), 1.2),
        goal_radius=GOAL_RADIUS,
        boxes=tuple(boxes),
    )
    return validate(scene)


SCENES = {
    "field_easy": lambda seed: obstacle_field(seed, 0.35),
    "field_dense": lambda seed: obstacle_field(seed, 0.8),
    "tunnel": tunnel,
}


def make_scene(name: str, seed: int) -> DroneScene:
    """``field_easy``, ``field_dense`` or ``tunnel`` for a seed."""
    if name not in SCENES:
        raise DroneSceneError(f"unknown drone scene {name!r}; choose from {sorted(SCENES)}")
    return SCENES[name](int(seed))
