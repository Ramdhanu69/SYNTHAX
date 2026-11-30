"""Structural diff between two ``Scene`` objects."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .schema import Scene


@dataclass(frozen=True)
class SceneObject:
    """Reference to an added or removed scene object."""

    kind: str
    id: str
    data: dict[str, Any]


@dataclass(frozen=True)
class ChangedObject:
    """A scene object present in both scenes whose fields differ."""

    kind: str
    id: str
    changed_fields: tuple[str, ...]
    before: dict[str, Any]
    after: dict[str, Any]


@dataclass(frozen=True)
class SceneDiff:
    """Differences between two scenes with a human-readable summary."""

    added: tuple[SceneObject, ...]
    removed: tuple[SceneObject, ...]
    changed: tuple[ChangedObject, ...]
    summary: str

    @property
    def is_identical(self) -> bool:
        return not (self.added or self.removed or self.changed)


def _index_scene(scene: Scene) -> dict[tuple[str, str], dict[str, Any]]:
    items: dict[tuple[str, str], dict[str, Any]] = {
        ("bounds", "bounds"): scene.bounds.to_dict(),
        ("ego", "ego"): scene.ego.to_dict(),
    }
    for o in scene.obstacles:
        items[("obstacle", o.id)] = o.to_dict()
    for a in scene.actors:
        items[("actor", a.id)] = a.to_dict()
    for p in scene.paths:
        items[("path", p.id)] = p.to_dict()
    return items


def _changed_fields(before: dict[str, Any], after: dict[str, Any]) -> tuple[str, ...]:
    keys = sorted(set(before) | set(after))
    return tuple(k for k in keys if before.get(k) != after.get(k))


def diff_scenes(a: Scene, b: Scene) -> SceneDiff:
    """Compare scenes ``a`` and ``b`` and return added, removed, and changed objects."""
    map_a = _index_scene(a)
    map_b = _index_scene(b)

    added: list[SceneObject] = []
    removed: list[SceneObject] = []
    changed: list[ChangedObject] = []

    for key in sorted(set(map_a) | set(map_b)):
        kind, obj_id = key
        in_a = key in map_a
        in_b = key in map_b
        if not in_a and in_b:
            added.append(SceneObject(kind=kind, id=obj_id, data=map_b[key]))
        elif in_a and not in_b:
            removed.append(SceneObject(kind=kind, id=obj_id, data=map_a[key]))
        elif map_a[key] != map_b[key]:
            fields = _changed_fields(map_a[key], map_b[key])
            changed.append(
                ChangedObject(
                    kind=kind,
                    id=obj_id,
                    changed_fields=fields,
                    before=map_a[key],
                    after=map_b[key],
                )
            )

    lines: list[str] = []
    for item in added:
        lines.append(f"+ {item.kind} {item.id}")
    for item in removed:
        lines.append(f"- {item.kind} {item.id}")
    for item in changed:
        lines.append(f"~ {item.kind} {item.id} ({', '.join(item.changed_fields)})")

    summary = "\n".join(lines) if lines else "No differences."
    return SceneDiff(
        added=tuple(added),
        removed=tuple(removed),
        changed=tuple(changed),
        summary=summary,
    )
