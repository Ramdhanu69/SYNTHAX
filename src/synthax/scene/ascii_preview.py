"""ASCII art preview renderer for a ``Scene``."""

from __future__ import annotations

from .schema import Scene


def _point_to_cell(
    x: float,
    y: float,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    cols: int,
    rows: int,
) -> tuple[int, int]:
    c = int((x - x0) / (x1 - x0) * cols)
    r = int((y1 - y) / (y1 - y0) * rows)
    c = max(0, min(cols - 1, c))
    r = max(0, min(rows - 1, r))
    return r, c


def render_ascii(
    scene: Scene,
    *,
    width: int = 40,
    height: int = 20,
    resolution: float | None = None,
) -> str:
    """Render ``scene`` as ASCII art.

    Legend: ``#`` boundary wall, ``X`` obstacle, ``E`` ego start, ``G`` goal,
    ``A`` actor, ``.`` free space.
    """
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    if resolution is not None:
        if resolution <= 0.0:
            raise ValueError("resolution must be positive")
        cols = max(1, round((x1 - x0) / resolution))
        rows = max(1, round((y1 - y0) / resolution))
    else:
        if width < 1 or height < 1:
            raise ValueError("width and height must be positive")
        cols, rows = width, height

    dx = (x1 - x0) / cols
    dy = (y1 - y0) / rows

    grid = [["." for _ in range(cols)] for _ in range(rows)]
    for r in range(rows):
        cy = y1 - (r + 0.5) * dy
        for c in range(cols):
            cx = x0 + (c + 0.5) * dx
            if any(o.contains(cx, cy) for o in scene.obstacles):
                grid[r][c] = "X"

    for actor in scene.actors:
        ar, ac = _point_to_cell(actor.pose[0], actor.pose[1], x0, y0, x1, y1, cols, rows)
        grid[ar][ac] = "A"

    gr, gc = _point_to_cell(
        scene.ego.goal.position[0], scene.ego.goal.position[1], x0, y0, x1, y1, cols, rows
    )
    grid[gr][gc] = "G"

    er, ec = _point_to_cell(scene.ego.pose[0], scene.ego.pose[1], x0, y0, x1, y1, cols, rows)
    grid[er][ec] = "E"

    lines = ["".join(row) for row in grid]
    if scene.bounds.walls:
        border = "#" * (cols + 2)
        lines = [border, *[f"#{line}#" for line in lines], border]
    return "\n".join(lines)
