"""The scenes a session can start from: scene files in a folder, and generators.

Ids: ``file:<stem>`` for ``<dir>/<stem>.json``, ``level`` (``generate_level(seed)``
through ``level_to_scene``; parameter ``seed``) and ``junction`` (``generate_junction``;
parameters ``seed`` (the level seed), ``traffic_level`` 0 to 3, ``drive_side`` left or
right), ``extra_bots`` (up to 4 driver names: ``oracle``, ``path``, ``blank`` or
``model:<id>``). ``upload:<id>`` scenes are added by the server (``add``). A file id is looked up in
the folder listing, never joined onto a path, so it cannot reach outside the folder.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from synthax.scene import Scene, SceneError, load_scene

from .session import JunctionSpec

MAX_SEED = 2**31 - 1
MAX_UPLOADS = 32

GENERATORS: dict[str, dict[str, Any]] = {
    "level": {
        "description": "A generated 10 x 10 m level with six boxes and a diffdrive robot.",
        "params": {"seed": {"type": "int", "min": 0, "max": MAX_SEED, "default": 0}},
    },
    "junction": {
        "description": "A four-way junction: a car among traffic bots.",
        "params": {
            "seed": {"type": "int", "min": 0, "max": MAX_SEED, "default": 40000},
            "traffic_level": {"type": "int", "min": 0, "max": 3, "default": 1},
            "drive_side": {"type": "choice", "choices": ["left", "right"], "default": "left"},
            "extra_bots": {"type": "drivers", "max": 4, "choices": ["oracle", "path", "blank"], "prefix": "model:", "default": []},
        },
    },
}


class LibraryError(ValueError):
    """An unknown scene id or a bad generator parameter."""


def describe(scene: Scene) -> dict[str, Any]:
    return {
        "name": scene.name,
        "description": scene.description,
        "bounds": scene.bounds.to_dict(),
        "obstacles": len(scene.obstacles),
        "actors": len(scene.actors),
        "ego": scene.ego.vehicle.type,
    }


def _param(spec: dict[str, Any], key: str, value: Any) -> Any:
    if spec["type"] == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise LibraryError(f"{key}: expected an integer, got {value!r}")
        if not spec["min"] <= value <= spec["max"]:
            raise LibraryError(f"{key}: must be {spec['min']} to {spec['max']}, got {value}")
        return value
    if spec["type"] == "drivers":
        if not isinstance(value, list) or len(value) > spec["max"]:
            raise LibraryError(f"{key}: expected a list of at most {spec['max']} driver names")
        for i, name in enumerate(value):
            known = name in spec["choices"] or (
                isinstance(name, str) and name.startswith(spec["prefix"]) and 0 < len(name) - len(spec["prefix"]) <= 80
            )
            if not known:
                raise LibraryError(f"{key}[{i}]: expected one of {', '.join(spec['choices'])} or {spec['prefix']}<id>, got {name!r}")
        return value
    if value not in spec["choices"]:
        raise LibraryError(f"{key}: expected one of {', '.join(spec['choices'])}, got {value!r}")
    return value


class SceneLibrary:
    """Scene files of one folder (optional), the generators, and uploaded scenes."""

    def __init__(self, scenes_dir: str | Path | None = None) -> None:
        self.scenes_dir = Path(scenes_dir) if scenes_dir is not None else None
        self._uploads: OrderedDict[str, Scene] = OrderedDict()
        self._lock = threading.Lock()

    def _files(self) -> dict[str, Path]:
        if self.scenes_dir is None or not self.scenes_dir.is_dir():
            return {}
        return {f"file:{path.stem}": path for path in sorted(self.scenes_dir.glob("*.json")) if path.is_file()}

    def entries(self) -> list[dict[str, Any]]:
        """Every scene id with its metadata, files first, then generators, then uploads."""
        out = []
        for sid, path in self._files().items():
            try:
                out.append({"id": sid, "kind": "file", **describe(load_scene(path))})
            except (SceneError, OSError) as e:
                out.append({"id": sid, "kind": "file", "error": str(e)})
        for gid, gen in GENERATORS.items():
            out.append({"id": gid, "kind": "generator", **gen})
        with self._lock:
            uploads = list(self._uploads.items())
        out.extend({"id": uid, "kind": "upload", **describe(scene)} for uid, scene in uploads)
        return out

    def add(self, uid: str, scene: Scene) -> None:
        """Keep an uploaded scene under ``upload:<uid>``; the oldest go beyond ``MAX_UPLOADS``."""
        with self._lock:
            self._uploads[f"upload:{uid}"] = scene
            while len(self._uploads) > MAX_UPLOADS:
                self._uploads.popitem(last=False)

    def resolve(self, scene_id: Any, params: dict[str, Any] | None = None) -> Scene | JunctionSpec:
        """The source of a session: a ``Scene`` or a ``JunctionSpec``."""
        params = dict(params or {})
        if not isinstance(scene_id, str):
            raise LibraryError(f"scene: expected a string id, got {scene_id!r}")
        if scene_id in GENERATORS:
            spec = GENERATORS[scene_id]["params"]
            unknown = sorted(set(params) - set(spec))
            if unknown:
                raise LibraryError(f"{unknown[0]}: unknown parameter for {scene_id}")
            values = {k: _param(s, k, params[k]) if k in params else s["default"] for k, s in spec.items()}
            if scene_id == "junction":
                return JunctionSpec(values["seed"], values["traffic_level"], values["drive_side"], tuple(values["extra_bots"]))
            from synthax.engine import generate_level
            from synthax.scene.convert import level_to_scene

            return level_to_scene(generate_level(values["seed"]))
        if params:
            raise LibraryError(f"{sorted(params)[0]}: scene {scene_id!r} takes no parameters")
        if scene_id.startswith("upload:"):
            with self._lock:
                scene = self._uploads.get(scene_id)
            if scene is None:
                raise LibraryError(f"scene: no uploaded scene {scene_id!r}")
            return scene
        path = self._files().get(scene_id)
        if path is None:
            raise LibraryError(f"scene: unknown id {scene_id!r}")
        try:
            return load_scene(path)
        except (SceneError, OSError) as e:
            raise LibraryError(f"scene {scene_id!r}: {e}") from e
