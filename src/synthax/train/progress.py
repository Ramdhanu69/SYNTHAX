"""Read a goal-only training run's ``progress.jsonl`` (``scripts/train_goal.py``) for display. Pure Python.

``summarize(path, kind, total_steps)`` gives the learning curve's points and where the run
is now: stage, rolling stage success, steps per second over the last ``SPEED_LINES``
lines, the time left at that speed, and the stage in plain words (``stage_text``). A
missing or empty file gives a summary with no points; a line cut off while being written
(the last one) is skipped.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from .curriculum import STAGES

SPEED_LINES = 10  # recent progress lines that set the speed and the time left
MAX_POINTS = 500  # curve points returned at most; stage changes are always kept

STAGE_TEXT: dict[str, dict[str, str]] = {
    "custom": {
        "a": "Learning to drive to a goal close by, with nothing in the way",
        "b": "Learning to reach the goal on an empty road",
        "c1": "Learning to steer around obstacles (a third of them)",
        "c2": "Learning to steer around obstacles (two thirds of them)",
        "c3": "Learning to steer around all the obstacles",
        "d": "Practising the whole map, moved a little each time",
    },
    "junction": {
        "a": "Learning to reach the goal on an empty road",
        "b": "Learning to handle light traffic",
        "c": "Learning to handle traffic",
        "d": "Learning to handle heavy traffic",
    },
}


def stage_text(kind: str, stage: str | None) -> str:
    if stage is None:
        return "Starting up"
    return STAGE_TEXT.get(kind, {}).get(stage, f"Stage {stage}")


def read_lines(path: str | Path) -> list[dict[str, Any]]:
    """The file's complete JSON lines; none when it does not exist yet."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    out = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue  # the line being written
        if isinstance(row, dict) and isinstance(row.get("step"), int):
            out.append(row)
    return out


def _point(row: dict[str, Any]) -> dict[str, Any]:
    return {"step": row["step"], "success": row.get("success"), "stage_success": row.get("stage_success"),
            "stage": row.get("stage")}


def summarize(path: str | Path, kind: str, total_steps: int) -> dict[str, Any]:
    rows = read_lines(path)
    names = [s["name"] for s in STAGES.get(kind, ())]
    last = rows[-1] if rows else {}
    stage = last.get("stage")
    starts = [i for i, r in enumerate(rows) if i == 0 or r.get("stage") != rows[i - 1].get("stage")]
    stride = max(1, math.ceil(len(rows) / MAX_POINTS))
    keep = set(range(0, len(rows), stride)) | set(starts) | ({len(rows) - 1} if rows else set())
    speed = eta = None
    recent = rows[-(SPEED_LINES + 1):]
    if len(recent) >= 2:
        steps = recent[-1]["step"] - recent[0]["step"]
        seconds = recent[-1].get("wall_seconds", 0) - recent[0].get("wall_seconds", 0)
        if steps > 0 and seconds > 0:
            speed = steps / seconds
            eta = max(0, total_steps - last["step"]) / speed
    return {
        "step": last.get("step", 0),
        "total_steps": total_steps,
        "wall_seconds": last.get("wall_seconds", 0.0),
        "stage": stage,
        "stage_number": names.index(stage) + 1 if stage in names else None,
        "stage_count": len(names),
        "stage_text": stage_text(kind, stage),
        "stage_success": last.get("stage_success"),
        "success": last.get("success"),
        "episodes": last.get("episodes", 0),
        "steps_per_second": speed,
        "eta_seconds": eta,
        "series": [_point(rows[i]) for i in sorted(keep)],
        "stage_changes": [{"step": rows[i]["step"], "stage": rows[i].get("stage")} for i in starts],
    }
