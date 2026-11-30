import csv
from pathlib import Path

import pytest

from synthax.sim.trace_tools import summarize_trace, trace_to_csv


def _synthetic_trace() -> dict:
    return {
        "scene": "synthetic_corridor",
        "dt": 0.1,
        "frames": [
            {
                "step": 0,
                "poses": {"ego": [0.0, 0.0, 0.0], "bot_1": [3.0, 0.0, 3.14]},
                "events": [],
            },
            {
                "step": 1,
                "poses": {"ego": [1.0, 0.0, 0.0], "bot_1": [2.0, 0.0, 3.14]},
                "events": [{"type": "actor_collision", "count": 2}],
            },
            {
                "step": 2,
                "poses": {"ego": [2.0, 0.0, 0.0], "bot_1": [2.5, 0.0, 3.14]},
                "events": [{"type": "collision", "with": "wall"}],
            },
            {
                "step": 3,
                "poses": {"ego": [3.0, 0.0, 0.0], "bot_1": [4.0, 0.0, 3.14]},
                "events": [{"type": "goal"}],
            },
        ],
    }


def test_summarize_trace():
    summary = summarize_trace(_synthetic_trace())
    assert summary.scene == "synthetic_corridor"
    assert summary.num_frames == 4
    assert summary.duration == pytest.approx(0.3)
    assert summary.min_clearance == pytest.approx(0.5)
    assert summary.collisions == 1
    assert summary.actor_collisions == 2
    assert summary.collided_with == ("wall",)
    assert summary.goal_reached is True


def test_summarize_trace_without_actors():
    trace = {
        "scene": "solo",
        "dt": 0.05,
        "frames": [{"step": 0, "poses": {"ego": [0.0, 0.0, 0.0]}, "events": []}],
    }
    summary = summarize_trace(trace)
    assert summary.duration == 0.0
    assert summary.min_clearance is None
    assert summary.collisions == 0
    assert summary.goal_reached is False


def test_trace_to_csv(tmp_path: Path):
    out = trace_to_csv(_synthetic_trace(), tmp_path / "trace.csv")
    with out.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    assert len(rows) == 8  # 4 frames * 2 vehicles
    assert rows[0]["vehicle_id"] == "ego"
    assert rows[1]["vehicle_id"] == "bot_1"
    assert rows[4]["events"] == "collision:wall"
    assert rows[6]["events"] == "goal"
