"""Load, validate, dump and hash scenes.

Serialization is canonical (sorted keys, compact separators, no NaN), so a scene
has one byte representation and one SHA-256 hash.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .schema import Scene, SceneError


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    d: dict = {}
    for key, value in pairs:
        if key in d:
            raise SceneError(f"{key}: duplicate key")
        d[key] = value
    return d


def _bad_constant(name: str) -> Any:
    raise SceneError(f"{name}: not a finite number")


def _check_relations(scene: Scene) -> None:
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    if not (x1 > x0 and y1 > y0):
        raise SceneError("bounds.max: must be greater than bounds.min in both axes")

    seen: set[str] = set()
    for group in ("obstacles", "actors", "paths"):
        for i, item in enumerate(getattr(scene, group)):
            if item.id in seen:
                raise SceneError(f"{group}[{i}].id: duplicate id {item.id!r}")
            seen.add(item.id)

    def in_bounds(xy: tuple[float, ...], path: str) -> None:
        if not (x0 <= xy[0] <= x1 and y0 <= xy[1] <= y1):
            raise SceneError(f"{path}: outside the bounds")

    solids = scene.static_obstacles()

    def free(xy: tuple[float, ...], path: str) -> None:
        in_bounds(xy, path)
        for o in solids:
            if o.contains(xy[0], xy[1]):
                raise SceneError(f"{path}: inside obstacle {o.id!r}")

    free(scene.ego.pose, "ego.pose")
    free(scene.ego.goal.position, "ego.goal.position")
    for i, actor in enumerate(scene.actors):
        free(actor.pose, f"actors[{i}].pose")
        for j, point in enumerate(actor.behavior.points):
            in_bounds(point, f"actors[{i}].behavior.points[{j}]")
    for i, route in enumerate(scene.paths):
        for j, point in enumerate(route.points):
            in_bounds(point, f"paths[{i}].points[{j}]")


def scene_from_dict(d: Any) -> Scene:
    """Parse and fully validate a scene. Raises ``SceneError`` naming the JSON path."""
    scene = Scene.from_dict(d)
    _check_relations(scene)
    return scene


def validate_scene(scene: Scene) -> None:
    """Raise ``SceneError`` unless ``scene`` passes every rule of the format."""
    scene_from_dict(scene.to_dict())


def scene_to_bytes(scene: Scene) -> bytes:
    text = json.dumps(scene.to_dict(), sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text.encode("utf-8")


def scene_hash(scene: Scene) -> str:
    return hashlib.sha256(scene_to_bytes(scene)).hexdigest()


def dump_scene(scene: Scene, path: str | Path) -> None:
    validate_scene(scene)
    Path(path).write_bytes(scene_to_bytes(scene))


def load_scene(path: str | Path) -> Scene:
    try:
        d = json.loads(
            Path(path).read_text(encoding="utf-8"),
            object_pairs_hook=_no_duplicates,
            parse_constant=_bad_constant,
        )
    except json.JSONDecodeError as e:
        raise SceneError(f"{path}: not valid JSON ({e})") from e
    return scene_from_dict(d)
