"""Replay traces: every vehicle pose per control step plus collision and goal events, as JSON.

Format: ``{"scene": name, "dt": seconds per frame, "frames": [frame, ...]}`` where a frame is
``{"step": k, "poses": {vehicle id: [x, y, yaw]}, "events": [event, ...]}``. Events are
``{"type": "collision", "with": "wall" or an actor id}``, ``{"type": "goal"}`` and
``{"type": "actor_collision", "count": n}`` (n new actor contacts in that step).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class TraceRecorder:
    """Call ``record`` after ``reset`` and after every ``step`` with ``world.snapshot()`` and the info."""

    def __init__(self, scene: str, dt: float) -> None:
        self.scene = scene
        self.dt = dt
        self.frames: list[dict[str, Any]] = []
        self._actor_collisions = 0

    def record(self, snapshot: dict[str, tuple[float, float, float]], info: dict[str, Any]) -> None:
        events: list[dict[str, Any]] = []
        if info.get("collided_with") is not None:
            events.append({"type": "collision", "with": info["collided_with"]})
        if info.get("success"):
            events.append({"type": "goal"})
        count = info.get("actor_collisions", 0)
        if count > self._actor_collisions:
            events.append({"type": "actor_collision", "count": count - self._actor_collisions})
        self._actor_collisions = count
        poses = {vid: [float(v) for v in pose] for vid, pose in snapshot.items()}
        self.frames.append({"step": len(self.frames), "poses": poses, "events": events})

    def to_dict(self) -> dict[str, Any]:
        return {"scene": self.scene, "dt": self.dt, "frames": self.frames}

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), separators=(",", ":")), encoding="utf-8")


def load_trace(path: str | Path) -> dict[str, Any]:
    """Read a trace file; raises ``ValueError`` if it does not have the trace's top-level keys."""
    trace = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(trace, dict) or set(trace) != {"scene", "dt", "frames"}:
        raise ValueError(f"{path}: not a scene trace (expected keys scene, dt, frames)")
    return trace
