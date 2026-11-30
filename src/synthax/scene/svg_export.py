"""Export a Scene as a standalone SVG document using the Python standard library."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

from .schema import Obstacle, Scene

SVG_NS = "http://www.w3.org/2000/svg"


def _fmt(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def _add_obstacle(parent: ET.Element, obs: Obstacle, max_y: float) -> None:
    cx, cy = obs.center
    sy = max_y - cy
    fill = "#475569" if obs.tag == "boundary" else "#64748b"
    if obs.shape == "cylinder":
        assert obs.radius is not None
        ET.SubElement(
            parent,
            f"{{{SVG_NS}}}circle",
            {
                "cx": _fmt(cx),
                "cy": _fmt(sy),
                "r": _fmt(obs.radius),
                "fill": fill,
                "data-kind": "obstacle",
                "data-id": obs.id,
            },
        )
        return

    assert obs.half_extents is not None
    hx, hy = obs.half_extents
    attrs = {
        "x": _fmt(cx - hx),
        "y": _fmt(sy - hy),
        "width": _fmt(2.0 * hx),
        "height": _fmt(2.0 * hy),
        "fill": fill,
        "data-kind": "obstacle",
        "data-id": obs.id,
    }
    if obs.yaw != 0.0:
        deg = -math.degrees(obs.yaw)
        attrs["transform"] = f"rotate({_fmt(deg)} {_fmt(cx)} {_fmt(sy)})"
    ET.SubElement(parent, f"{{{SVG_NS}}}rect", attrs)


def _add_vehicle(
    parent: ET.Element,
    pose: tuple[float, float, float],
    max_y: float,
    *,
    fill: str,
    kind: str,
    obj_id: str,
    radius: float = 0.22,
) -> None:
    x, y, yaw = pose
    sy = max_y - y
    # Triangle pointing in heading direction (+x in local frame, y-flipped in SVG).
    pts_local = [(radius * 1.2, 0.0), (-radius * 0.8, radius * 0.75), (-radius * 0.8, -radius * 0.75)]
    c, s = math.cos(yaw), math.sin(yaw)
    pts = []
    for lx, ly in pts_local:
        wx = x + c * lx - s * ly
        wy = y + s * lx + c * ly
        pts.append(f"{_fmt(wx)},{_fmt(max_y - wy)}")
    ET.SubElement(
        parent,
        f"{{{SVG_NS}}}polygon",
        {
            "points": " ".join(pts),
            "fill": fill,
            "data-kind": kind,
            "data-id": obj_id,
        },
    )


def scene_to_svg(scene: Scene, *, scale: float = 40.0, padding: float = 0.5) -> str:
    """Render ``scene`` as a standalone SVG string with no external references."""
    ET.register_namespace("", SVG_NS)
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    vx0 = x0 - padding
    vy0 = -padding
    vw = (x1 - x0) + 2.0 * padding
    vh = (y1 - y0) + 2.0 * padding

    root = ET.Element(
        f"{{{SVG_NS}}}svg",
        {
            "viewBox": f"{_fmt(vx0)} {_fmt(vy0)} {_fmt(vw)} {_fmt(vh)}",
            "width": _fmt(vw * scale),
            "height": _fmt(vh * scale),
        },
    )

    ET.SubElement(
        root,
        f"{{{SVG_NS}}}rect",
        {
            "x": _fmt(x0),
            "y": "0",
            "width": _fmt(x1 - x0),
            "height": _fmt(y1 - y0),
            "fill": "#f8fafc",
            "stroke": "#cbd5e1",
            "stroke-width": "0.04",
            "data-kind": "bounds",
        },
    )

    for path in scene.paths:
        pts = " ".join(f"{_fmt(px)},{_fmt(y1 - py)}" for px, py in path.points)
        ET.SubElement(
            root,
            f"{{{SVG_NS}}}polyline",
            {
                "points": pts,
                "fill": "none",
                "stroke": "#94a3b8" if path.kind == "lane" else "#38bdf8",
                "stroke-width": _fmt(min(path.width * 0.25, 0.2)),
                "stroke-dasharray": "0.2 0.15",
                "data-kind": "path",
                "data-id": path.id,
            },
        )

    for obs in scene.static_obstacles():
        _add_obstacle(root, obs, y1)

    gx, gy = scene.ego.goal.position
    ET.SubElement(
        root,
        f"{{{SVG_NS}}}circle",
        {
            "cx": _fmt(gx),
            "cy": _fmt(y1 - gy),
            "r": _fmt(scene.ego.goal.radius),
            "fill": "#22c55e",
            "fill-opacity": "0.35",
            "stroke": "#16a34a",
            "stroke-width": "0.05",
            "data-kind": "goal",
        },
    )

    _add_vehicle(root, scene.ego.pose, y1, fill="#2563eb", kind="ego", obj_id="ego")

    for actor in scene.actors:
        _add_vehicle(root, actor.pose, y1, fill="#ea580c", kind="actor", obj_id=actor.id)

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def export_svg(scene: Scene, path: str | Path, *, scale: float = 40.0, padding: float = 0.5) -> Path:
    """Write ``scene`` as a standalone SVG file at ``path``."""
    out = Path(path)
    out.write_text(scene_to_svg(scene, scale=scale, padding=padding), encoding="utf-8")
    return out
