"""Summarize simulation traces and export them to CSV."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TraceSummary:
    scene: str
    dt: float
    num_frames: int
    duration: float
    min_clearance: float | None
    collisions: int
    actor_collisions: int
    collided_with: tuple[str, ...]
    goal_reached: bool


def _validate_trace(trace: dict[str, Any]) -> None:
    if not isinstance(trace, dict) or not {"scene", "dt", "frames"}.issubset(trace):
        raise ValueError("trace must be a dict with keys 'scene', 'dt', and 'frames'")


def summarize_trace(trace: dict[str, Any]) -> TraceSummary:
    """Compute duration, minimum ego-to-actor clearance, collisions, and goal status."""
    _validate_trace(trace)
    dt = float(trace["dt"])
    frames = trace["frames"]
    num_frames = len(frames)
    duration = round(max(0, num_frames - 1) * dt, 9)

    min_clearance: float | None = None
    collisions = 0
    actor_collisions = 0
    collided_with: list[str] = []
    goal_reached = False

    for frame in frames:
        poses: dict[str, list[float]] = frame.get("poses", {})
        ego_pose = poses.get("ego")
        if ego_pose is not None:
            ex, ey = float(ego_pose[0]), float(ego_pose[1])
            for vid, pose in poses.items():
                if vid == "ego":
                    continue
                dist = math.hypot(ex - float(pose[0]), ey - float(pose[1]))
                if min_clearance is None or dist < min_clearance:
                    min_clearance = dist

        for ev in frame.get("events", []):
            ev_type = ev.get("type")
            if ev_type == "collision":
                collisions += 1
                target = str(ev.get("with", ""))
                if target and target not in collided_with:
                    collided_with.append(target)
            elif ev_type == "actor_collision":
                actor_collisions += int(ev.get("count", 1))
            elif ev_type == "goal":
                goal_reached = True

    return TraceSummary(
        scene=str(trace["scene"]),
        dt=dt,
        num_frames=num_frames,
        duration=duration,
        min_clearance=min_clearance,
        collisions=collisions,
        actor_collisions=actor_collisions,
        collided_with=tuple(collided_with),
        goal_reached=goal_reached,
    )


def _format_events(events: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for ev in events:
        ev_type = ev.get("type", "")
        if ev_type == "collision":
            parts.append(f"collision:{ev.get('with', '')}")
        elif ev_type == "actor_collision":
            parts.append(f"actor_collision:{ev.get('count', 1)}")
        elif ev_type:
            parts.append(str(ev_type))
    return ";".join(parts)


def trace_to_csv(trace: dict[str, Any], path: str | Path) -> Path:
    """Export per-frame vehicle poses and events from ``trace`` to a CSV file."""
    _validate_trace(trace)
    dt = float(trace["dt"])
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = ["step", "time", "vehicle_id", "x", "y", "yaw", "events"]
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for frame in trace["frames"]:
            step = int(frame["step"])
            t = round(step * dt, 9)
            events_str = _format_events(frame.get("events", []))
            poses: dict[str, list[float]] = frame.get("poses", {})
            ordered_ids = sorted(poses, key=lambda vid: (0 if vid == "ego" else 1, vid))
            for vid in ordered_ids:
                x, y, yaw = poses[vid]
                writer.writerow(
                    {
                        "step": step,
                        "time": t,
                        "vehicle_id": vid,
                        "x": x,
                        "y": y,
                        "yaw": yaw,
                        "events": events_str,
                    }
                )
    return out
