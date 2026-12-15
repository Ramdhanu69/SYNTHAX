"""``DroneGoalSource``: drone scenes for a curriculum stage, built from the generators in ``scenes.py``.

A stage is a dict with exactly these keys:

================== ===========================================================================
Key                Meaning
================== ===========================================================================
name               a drone curriculum stage name (``synthax.train.curriculum.STAGES["drone"]``)
kind               ``field`` (``obstacle_field``) or ``tunnel`` (``tunnel``)
density            the field generator's density in [0, 1] (0.35 is ``field_easy``, 0.8
                   ``field_dense``); None for the tunnel
goal_distance      m, or None: the goal moves toward the start until it is this far away
                   horizontally; its height stays
obstacle_fraction  the seeded fraction of the boxes kept (a tunnel always keeps its walls)
jitter             field only: the goal gets a seeded height and sideways position
================== ===========================================================================

The scene of level seed ``n`` starts from the generator's scene of ``n``, so a stage with all boxes, no
goal move and no jitter gives exactly the shipped scene (``make_scene``). Dropping boxes never closes the
generator's free corridor. A jittered goal is redrawn until the scene validates and stays reachable for
a body of ``CORRIDOR / 2``, up to ``MAX_REDRAWS`` times, then the unjittered goal is used.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import numpy as np

from ..train.curriculum import STAGES
from .scenes import CORRIDOR, DroneScene, DroneSceneError, obstacle_field, reachable, tunnel, validate

STAGE_KEYS = frozenset({"name", "kind", "density", "goal_distance", "obstacle_fraction", "jitter"})
FULL_STAGE = {"name": "full", "kind": "field", "density": 0.35, "goal_distance": None, "obstacle_fraction": 1.0,
              "jitter": False}  # field_easy as shipped
MAX_REDRAWS = 20
JITTER_MARGIN = 1.0  # m: a jittered goal keeps this far from the side walls
JITTER_LOW = 0.5  # m: lowest jittered goal height; the highest is the ceiling minus this


def check_stage(stage: Any) -> dict[str, Any] | None:
    """Return ``stage`` (None or a stage dict), or raise ``DroneSceneError`` naming what is wrong."""
    if stage is None:
        return None
    if not isinstance(stage, dict) or set(stage) != STAGE_KEYS:
        raise DroneSceneError(f"a drone stage needs exactly the keys {', '.join(sorted(STAGE_KEYS))}")
    names = [s["name"] for s in STAGES["drone"]]
    if stage["name"] not in names:
        raise DroneSceneError(f"unknown drone stage {str(stage['name'])[:40]!r}; choose from {', '.join(names)}")
    if stage["kind"] not in ("field", "tunnel"):
        raise DroneSceneError(f"stage kind must be field or tunnel, got {stage['kind']!r}")
    if stage["kind"] == "field":
        if not isinstance(stage["density"], (int, float)) or not 0.0 <= stage["density"] <= 1.0:
            raise DroneSceneError("a field stage needs a density from 0 to 1")
    elif stage["density"] is not None or stage["jitter"]:
        raise DroneSceneError("a tunnel stage has no density and no jitter")
    d = stage["goal_distance"]
    if d is not None and (not isinstance(d, (int, float)) or not math.isfinite(d) or d <= 0.0):
        raise DroneSceneError("goal_distance must be None or a positive number of metres")
    f = stage["obstacle_fraction"]
    if not isinstance(f, (int, float)) or not 0.0 <= f <= 1.0:
        raise DroneSceneError("obstacle_fraction must be from 0 to 1")
    if not isinstance(stage["jitter"], bool):
        raise DroneSceneError("jitter must be true or false")
    return stage


class DroneGoalSource:
    """Scene source for ``DroneEnv``: ``scene(level_seed)`` under the current ``stage`` (None: ``FULL_STAGE``)."""

    def __init__(self, stage: dict[str, Any] | None = None) -> None:
        self.stage = check_stage(stage)

    def set_stage(self, stage: dict[str, Any] | None) -> None:
        self.stage = check_stage(stage)

    def scene(self, level_seed: int) -> DroneScene:
        s = self.stage or FULL_STAGE
        n = int(level_seed)
        base = tunnel(n) if s["kind"] == "tunnel" else obstacle_field(n, float(s["density"]))
        scene = dataclasses.replace(base, boxes=_kept(base.boxes, s["obstacle_fraction"], n))
        if s["jitter"]:
            rng = np.random.default_rng([n, 2])
            for _ in range(MAX_REDRAWS):
                moved = _moved(dataclasses.replace(scene, goal=_jittered(scene, rng)), s["goal_distance"])
                try:
                    validate(moved)
                except DroneSceneError:
                    continue
                if reachable(moved, CORRIDOR / 2.0):
                    return moved
        return validate(_moved(scene, s["goal_distance"]))


def _kept(boxes: tuple, fraction: float, seed: int) -> tuple:
    walls = [b for b in boxes if b.kind == "tunnel"]
    others = [b for b in boxes if b.kind != "tunnel"]
    keep = round(len(others) * fraction)
    if keep == len(others):
        return boxes
    chosen = set(int(i) for i in np.random.default_rng([seed, 1]).permutation(len(others))[:keep])
    return tuple(walls) + tuple(b for i, b in enumerate(others) if i in chosen)


def _jittered(scene: DroneScene, rng: np.random.Generator) -> tuple[float, float, float]:
    _, sy, sz = scene.size
    y = float(rng.uniform(JITTER_MARGIN, sy - JITTER_MARGIN))
    z = float(rng.uniform(JITTER_LOW, sz - JITTER_LOW))
    return (scene.goal[0], y, z)


def _moved(scene: DroneScene, goal_distance: float | None) -> DroneScene:
    if goal_distance is None:
        return scene
    (sx, sy), (gx, gy, gz) = scene.start[:2], scene.goal
    d = math.hypot(gx - sx, gy - sy)
    if goal_distance >= d:
        return scene
    f = goal_distance / d
    return dataclasses.replace(scene, goal=(sx + f * (gx - sx), sy + f * (gy - sy), gz))
