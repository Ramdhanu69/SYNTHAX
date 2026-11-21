"""Scenes as data: a JSON file format with a strict validator.

Importing this package pulls in no physics. ``synthax.scene.convert`` and
``synthax.scene.raster`` reuse the engine's grid and level code, so import
those two explicitly.
"""

from .io import (
    dump_scene,
    load_scene,
    scene_from_dict,
    scene_hash,
    scene_to_bytes,
    validate_scene,
)
from .schema import (
    ActorSpec,
    Behavior,
    Bounds,
    EgoSpec,
    Goal,
    Obstacle,
    PathSpec,
    Scene,
    SceneError,
    VehicleSpec,
)

__all__ = [
    "ActorSpec",
    "Behavior",
    "Bounds",
    "EgoSpec",
    "Goal",
    "Obstacle",
    "PathSpec",
    "Scene",
    "SceneError",
    "VehicleSpec",
    "dump_scene",
    "load_scene",
    "scene_from_dict",
    "scene_hash",
    "scene_to_bytes",
    "validate_scene",
]
