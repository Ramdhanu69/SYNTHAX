"""``scene_from_image``: a top-down plan image becomes a ``Scene``.

The image spans ``width_m`` metres; the height follows from the aspect ratio. Bounds are
centred on the origin, x to the right and y up (image rows grow downward). Dark pixels
are obstacles (Otsu threshold, ``dark_is_obstacle=False`` inverts), covered by
axis-aligned boxes ``o1``, ``o2``, ... in raster order. A green blob is the ego start
and a red blob the goal (``markers``); marker pixels are floor. Without markers, the
start is the free cell nearest the middle of the left edge and the goal the one nearest
the middle of the right edge, where free means the robot body fits there.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from synthax.scene.io import validate_scene
from synthax.scene.schema import Bounds, EgoSpec, Goal, Obstacle, Scene, SceneError, VehicleSpec

from .components import label_components
from .markers import find_markers
from .mask import obstacle_mask, open_mask
from .png import read_png
from .rects import component_rectangles

GOAL_RADIUS = 0.4  # m, as level scenes


def _image(source: str | Path | bytes | np.ndarray) -> np.ndarray:
    if isinstance(source, np.ndarray):
        img = source if source.ndim == 3 else source[:, :, None]
        if img.dtype != np.uint8:
            raise SceneError(f"image: expected uint8 pixels, got {img.dtype}")
        return img
    return read_png(source)


def _free_point(scene: Scene, target: tuple[float, float], blocked: np.ndarray, resolution: float) -> tuple[float, float]:
    """Centre of the free grid cell nearest ``target``."""
    free = np.argwhere(~blocked)
    if free.size == 0:
        raise SceneError("image: no free space where the robot fits")
    x0, y0 = scene.bounds.min
    xs = x0 + (free[:, 0] + 0.5) * resolution
    ys = y0 + (free[:, 1] + 0.5) * resolution
    best = int(np.argmin(np.hypot(xs - target[0], ys - target[1])))
    return float(xs[best]), float(ys[best])


def _distance(o: Obstacle, x: float, y: float) -> float:
    dx, dy = x - o.center[0], y - o.center[1]
    if o.shape == "cylinder":
        return max(math.hypot(dx, dy) - o.radius, 0.0)  # type: ignore[operator]
    c, s = math.cos(o.yaw), math.sin(o.yaw)
    hx, hy = o.half_extents  # type: ignore[misc]
    return math.hypot(max(abs(c * dx + s * dy) - hx, 0.0), max(abs(-s * dx + c * dy) - hy, 0.0))


def _names(ids: list[str], limit: int = 8) -> str:
    shown = ", ".join(ids[:limit])
    return shown + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def check_route(scene: Scene, inflation: float | None = None) -> None:
    """Raise ``SceneError`` unless the robot has a route from the ego pose to the goal.

    Uses ``synthax.scene.raster.plan_route`` (A* on the occupancy grid inflated by the
    robot radius plus margin). The error names what blocks: the obstacles too close to
    the start or goal, or the obstacles that close off the start's free region.
    """
    from synthax.scene.raster import DEFAULT_INFLATION, GRID_RESOLUTION, occupancy_grid, plan_route, world_to_cell

    r = DEFAULT_INFLATION if inflation is None else inflation
    start, goal = scene.ego.pose[:2], scene.ego.goal.position
    if plan_route(scene, start, goal, inflation=r) is not None:
        return
    solids = scene.static_obstacles()
    for label, (x, y) in (("start", start), ("goal", goal)):
        near = [o.id for o in solids if _distance(o, x, y) < r]
        if near:
            raise SceneError(
                f"no route: the {label} ({x:.2f}, {y:.2f}) is within {r:.2f} m of {_names(near)}; the robot does not fit there"
            )
    blocked = occupancy_grid(scene, GRID_RESOLUTION, r)
    labels, _ = label_components(~blocked)
    region = labels == labels[world_to_cell(*start, scene.bounds, GRID_RESOLUTION)]
    ring = np.zeros_like(region)  # blocked cells next to the start's region
    ring[1:, :] |= region[:-1, :]
    ring[:-1, :] |= region[1:, :]
    ring[:, 1:] |= region[:, :-1]
    ring[:, :-1] |= region[:, 1:]
    ring &= blocked
    x0, y0 = scene.bounds.min
    pts = [(x0 + (i + 0.5) * GRID_RESOLUTION, y0 + (j + 0.5) * GRID_RESOLUTION) for i, j in np.argwhere(ring)]
    closing = [o.id for o in solids if any(_distance(o, x, y) < r for x, y in pts)]
    ii, jj = np.nonzero(region)
    raise SceneError(
        f"no route from the start ({start[0]:.2f}, {start[1]:.2f}) to the goal ({goal[0]:.2f}, {goal[1]:.2f}): "
        f"the start's free region (x {x0 + ii.min() * GRID_RESOLUTION:.2f} to {x0 + (ii.max() + 1) * GRID_RESOLUTION:.2f}, "
        f"y {y0 + jj.min() * GRID_RESOLUTION:.2f} to {y0 + (jj.max() + 1) * GRID_RESOLUTION:.2f}) "
        f"is closed off by {_names(closing)}"
    )


def scene_from_image(
    source: str | Path | bytes | np.ndarray,
    width_m: float,
    *,
    name: str = "",
    dark_is_obstacle: bool = True,
    threshold: int | None = None,
    min_area: int = 4,
    min_gap: float | None = None,
    require_route: bool = True,
    walls: bool = True,
    vehicle: str = "diffdrive",
    goal_radius: float = GOAL_RADIUS,
) -> Scene:
    """Build and validate a scene from a plan image (path, PNG bytes or ``uint8`` array).

    ``min_area`` (pixels) drops smaller dark specks. ``min_gap`` (m) drops obstacle
    slivers thinner than that (a morphological opening), for example anti-aliased
    edges or stray lines narrower than the robot. With ``require_route`` (default) the
    scene must have a route for the robot from start to goal (``check_route``). Raises
    ``SceneError`` when the result is not a valid scene, for example when a marker lies
    inside an obstacle.
    """
    if isinstance(width_m, bool) or not isinstance(width_m, (int, float)) or not (math.isfinite(width_m) and width_m > 0):
        raise SceneError(f"width_m: must be a positive number, got {width_m!r}")
    if min_gap is not None and not (isinstance(min_gap, (int, float)) and math.isfinite(min_gap) and min_gap >= 0):
        raise SceneError(f"min_gap: must be a non-negative number, got {min_gap!r}")
    img = _image(source)
    h_px, w_px = img.shape[:2]
    scale = float(width_m) / w_px  # metres per pixel
    hw, hh = w_px * scale / 2.0, h_px * scale / 2.0
    bounds = Bounds(min=(-hw, -hh), max=(hw, hh), walls=walls)

    markers = find_markers(img)
    mask = obstacle_mask(img, dark_is_obstacle=dark_is_obstacle, threshold=threshold) & ~markers.pixels
    if min_gap:
        mask = open_mask(mask, math.ceil(min_gap / scale - 1e-9))
    labels, count = label_components(mask, min_area=min_area)
    obstacles = []
    for rects in component_rectangles(labels, count):
        for r0, c0, r1, c1 in rects:
            obstacles.append(
                Obstacle(
                    id=f"o{len(obstacles) + 1}",
                    shape="box",
                    center=(-hw + (c0 + c1) / 2.0 * scale, hh - (r0 + r1) / 2.0 * scale),
                    half_extents=((c1 - c0) / 2.0 * scale, (r1 - r0) / 2.0 * scale),
                    tag="image",
                )
            )

    def world(px: tuple[float, float]) -> tuple[float, float]:
        return -hw + px[0] * scale, hh - px[1] * scale

    placeholder = EgoSpec(VehicleSpec(vehicle), (0.0, 0.0, 0.0), Goal((0.0, 0.0), goal_radius))
    draft = Scene(bounds=bounds, ego=placeholder, name=name, obstacles=tuple(obstacles))
    start = world(markers.start) if markers.start is not None else None
    goal = world(markers.goal) if markers.goal is not None else None
    if start is None or goal is None:
        from synthax.scene.raster import GRID_RESOLUTION, occupancy_grid

        blocked = occupancy_grid(draft)
        if start is None:
            start = _free_point(draft, (-hw, 0.0), blocked, GRID_RESOLUTION)
        if goal is None:
            goal = _free_point(draft, (hw, 0.0), blocked, GRID_RESOLUTION)
    heading = math.atan2(goal[1] - start[1], goal[0] - start[0])
    scene = Scene(
        bounds=bounds,
        ego=EgoSpec(VehicleSpec(vehicle), (start[0], start[1], heading), Goal(goal, goal_radius)),
        name=name,
        description=f"Imported from a {w_px}x{h_px} pixel image at {scale:.4g} m per pixel.",
        obstacles=tuple(obstacles),
        metadata={"source": "image", "pixels": [w_px, h_px], "metres_per_pixel": scale},
    )
    validate_scene(scene)
    if require_route:
        check_route(scene)
    return scene
