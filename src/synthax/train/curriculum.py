"""Staged curriculum for the goal-only learners (``synthax.sim.goal_env``, ``synthax.drone.env``). Pure Python.

A ``Curriculum`` holds the current stage of a custom map, the junction or the drone. Record each
finished episode's success; when the success rate over the last ``window`` episodes of the
stage reaches ``threshold``, the next stage starts (with an empty window). It never goes
back. ``reset_options()`` gives the stage to the environment: ``env.reset(options=...)``.

Custom map stages (read by ``CustomSource``): ``goal_distance`` m (None: the map's goal),
``obstacles`` the fraction of the map's obstacles kept, ``jitter`` on or off.

==== ==================================== ============== ========= ======
Name Meaning                              goal_distance  obstacles jitter
==== ==================================== ============== ========= ======
a    goal close, no obstacles             2 m            0         off
b    full distance, no obstacles          None           0         off
c1   a third of the obstacles             None           1/3       off
c2   two thirds of the obstacles          None           2/3       off
c3   all obstacles                        None           1         off
d    the full map with jitter             None           1         on
==== ==================================== ============== ========= ======

Junction stages (read by ``JunctionGoalSource``): ``traffic_level`` 0 (empty road), 1, 2, 3
for stages a to d.

Drone stages (read by ``synthax.drone.stages.DroneGoalSource``, which documents the keys):

==== ======================================== ====== ======= ============= ========= ======
Name Meaning                                  kind   density goal_distance obstacles jitter
==== ======================================== ====== ======= ============= ========= ======
a    empty arena, goal about 2 m away         field  0.35    2 m           0         off
b    empty arena, goal at full distance       field  0.35    None          0         off
c    empty arena, goal at random heights and  field  0.35    None          0         on
     sideways positions
d1   a third of the ``field_easy`` boxes      field  0.35    None          1/3       off
d2   two thirds of the ``field_easy`` boxes   field  0.35    None          2/3       off
d3   the full ``field_easy`` layout           field  0.35    None          1         off
e    ``field_dense``                          field  0.8     None          1         off
f    the tunnel                               tunnel None    None          1         off
==== ======================================== ====== ======= ============= ========= ======
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CLOSE_GOAL = 2.0  # m: the goal distance of stage a
WINDOW = 100  # episodes in the rolling success rate
THRESHOLD = 0.7  # rolling success rate that promotes

STAGES: dict[str, tuple[dict[str, Any], ...]] = {
    "custom": (
        {"name": "a", "goal_distance": CLOSE_GOAL, "obstacles": 0.0, "jitter": False},
        {"name": "b", "goal_distance": None, "obstacles": 0.0, "jitter": False},
        {"name": "c1", "goal_distance": None, "obstacles": 1 / 3, "jitter": False},
        {"name": "c2", "goal_distance": None, "obstacles": 2 / 3, "jitter": False},
        {"name": "c3", "goal_distance": None, "obstacles": 1.0, "jitter": False},
        {"name": "d", "goal_distance": None, "obstacles": 1.0, "jitter": True},
    ),
    "junction": tuple({"name": name, "traffic_level": level} for level, name in enumerate("abcd")),
    "drone": tuple(
        {"name": name, "kind": kind, "density": density, "goal_distance": distance, "obstacle_fraction": fraction,
         "jitter": jitter}
        for name, kind, density, distance, fraction, jitter in (
            ("a", "field", 0.35, CLOSE_GOAL, 0.0, False),
            ("b", "field", 0.35, None, 0.0, False),
            ("c", "field", 0.35, None, 0.0, True),
            ("d1", "field", 0.35, None, 1 / 3, False),
            ("d2", "field", 0.35, None, 2 / 3, False),
            ("d3", "field", 0.35, None, 1.0, False),
            ("e", "field", 0.8, None, 1.0, False),
            ("f", "tunnel", None, None, 1.0, False),
        )
    ),
}


class Curriculum:
    """The stage of a ``kind`` (``custom``, ``junction`` or ``drone``) curriculum; see the module docstring."""

    def __init__(self, kind: str, window: int = WINDOW, threshold: float = THRESHOLD) -> None:
        if kind not in STAGES:
            raise ValueError(f"kind must be one of {', '.join(STAGES)}, got {kind!r}")
        if window < 1 or not 0.0 < threshold <= 1.0:
            raise ValueError("window must be at least 1 and threshold in (0, 1]")
        self.kind = kind
        self.window = window
        self.threshold = threshold
        self.index = 0
        self.results: list[bool] = []  # the stage's last `window` outcomes
        self.episodes = 0
        self.promotions: list[dict[str, Any]] = []  # {"stage", "episode"} when each later stage began

    @property
    def stages(self) -> tuple[dict[str, Any], ...]:
        return STAGES[self.kind]

    @property
    def stage(self) -> dict[str, Any]:
        return dict(self.stages[self.index])

    @property
    def final(self) -> bool:
        return self.index == len(self.stages) - 1

    def success_rate(self) -> float | None:
        """Success rate over the stage's last ``window`` episodes (None before the first)."""
        return sum(self.results) / len(self.results) if self.results else None

    def record(self, success: bool) -> bool:
        """Add one episode of the current stage; returns True when it promotes."""
        self.episodes += 1
        self.results = (self.results + [bool(success)])[-self.window :]
        if self.final or len(self.results) < self.window or self.success_rate() < self.threshold:  # type: ignore[operator]
            return False
        self.index += 1
        self.results = []
        self.promotions.append({"stage": self.stages[self.index]["name"], "episode": self.episodes})
        return True

    def reset_options(self) -> dict[str, Any]:
        return {"stage": self.stage}

    def state(self) -> dict[str, Any]:
        return {
            "kind": self.kind, "window": self.window, "threshold": self.threshold, "index": self.index,
            "results": list(self.results), "episodes": self.episodes, "promotions": [dict(p) for p in self.promotions],
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> Curriculum:
        out = cls(state["kind"], state["window"], state["threshold"])
        if not 0 <= state["index"] < len(out.stages):
            raise ValueError(f"stage index {state['index']} is out of range")
        out.index = state["index"]
        out.results = [bool(r) for r in state["results"]][-out.window :]
        out.episodes = int(state["episodes"])
        out.promotions = [dict(p) for p in state["promotions"]]
        return out

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.state()), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Curriculum:
        return cls.from_state(json.loads(Path(path).read_text(encoding="utf-8")))
