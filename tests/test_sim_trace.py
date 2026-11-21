"""Trace recorder: round trip, frame count and events."""

import json

import numpy as np
import pytest

from synthax.scene import ActorSpec, Behavior, Bounds, EgoSpec, Goal, Scene, VehicleSpec
from synthax.sim import SceneEnv
from synthax.sim.trace import TraceRecorder, load_trace

DIFFDRIVE = VehicleSpec("diffdrive")


def test_trace_round_trip_frames_and_events(tmp_path):
    scene = Scene(
        name="trace_test",
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(DIFFDRIVE, (0.0, 0.0, 0.0), Goal((4.0, 4.0), 0.4)),
        actors=(ActorSpec("blocker", DIFFDRIVE, (1.0, 0.0, 0.0), Behavior("stationary")),),
    )
    env = SceneEnv(scene)
    recorder = TraceRecorder(scene.name, 1.0 / env.config.control_hz)
    _, info = env.reset(seed=0)
    recorder.record(env.world.snapshot(), info)
    steps = 0
    while True:
        _, _, terminated, truncated, info = env.step(np.ones(2, dtype=np.float32))
        recorder.record(env.world.snapshot(), info)
        steps += 1
        if terminated or truncated:
            break
    env.close()

    path = tmp_path / "trace.json"
    recorder.save(path)
    trace = load_trace(path)
    assert trace == recorder.to_dict()
    assert trace["scene"] == "trace_test" and trace["dt"] == pytest.approx(1.0 / 30.0)
    assert len(trace["frames"]) == steps + 1
    assert [f["step"] for f in trace["frames"]] == list(range(steps + 1))
    assert set(trace["frames"][0]["poses"]) == {"ego", "blocker"}
    assert trace["frames"][-1]["events"] == [{"type": "collision", "with": "blocker"}]
    assert all(f["events"] == [] for f in trace["frames"][:-1])


def test_load_trace_rejects_other_json(tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"frames": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="not a scene trace"):
        load_trace(path)


def test_goal_and_actor_collision_events():
    recorder = TraceRecorder("s", 0.1)
    poses = {"ego": (0.0, 0.0, 0.0)}
    recorder.record(poses, {"collided_with": None, "success": False, "actor_collisions": 0})
    recorder.record(poses, {"collided_with": None, "success": False, "actor_collisions": 2})
    recorder.record(poses, {"collided_with": None, "success": True, "actor_collisions": 2})
    assert [f["events"] for f in recorder.frames] == [
        [],
        [{"type": "actor_collision", "count": 2}],
        [{"type": "goal"}],
    ]
