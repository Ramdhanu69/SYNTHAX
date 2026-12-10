"""Evaluation jobs with goal-only models on a saved custom map and the junction, against the baselines."""

import time

import pytest
from server_helpers import Live

from synthax.models.builtin import PathModel
from synthax.models.registry import ModelRegistry
from synthax.server.evaljobs import JobError, parse_spec
from test_goal_env import NARROW_GAP
from test_goal_seat import goal_model


@pytest.fixture
def live(tmp_path):
    models = tmp_path / "models"
    models.mkdir()
    goal_model(24).save(models / "goal24.npz")
    goal_model(36, 1).save(models / "goal36.npz")
    server = Live(scenes_dir="scenes", models_dir=models, custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    yield server
    server.close()


def finished(live, job, timeout=50):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        view = live.call("GET", f"/api/eval/{job['id']}")[1]
        if view["status"] != "running":
            return view
        time.sleep(0.1)
    raise AssertionError(view)


def test_map_specs():
    spec = parse_spec({"models": ["npz:x", "random"], "map": "narrow-gap-714a20d3.json", "episodes": 5, "seed_start": 50000})
    assert spec.map == "narrow-gap-714a20d3.json" and spec.scene == "map:narrow-gap-714a20d3.json"
    assert parse_spec({"models": ["zero"]}).map is None
    for body, needle in (
        ({"models": ["zero"], "map": "x-0123abcd.json", "scene": "junction"}, "not both"),
        ({"models": ["zero"], "map": "../x.json"}, "file name"),
        ({"models": ["zero"], "map": 3}, "file name"),
        ({"models": ["zero"], "map": "x-0123abcd.json", "traffic_level": 1}, "junction only"),
    ):
        with pytest.raises(JobError, match=needle):
            parse_spec(body)


def test_the_path_expert_needs_a_car_route(tmp_path):
    from synthax.engine import generate_level
    from synthax.scene.convert import level_to_scene
    from synthax.server.session import SimSession

    session = SimSession(level_to_scene(generate_level(0)))  # a diffdrive level
    try:
        entry = {e["id"]: e for e in ModelRegistry(tmp_path / "m").entries(session.env)}["path"]
        assert entry["compatible"] is False and "route" in entry["reason"]
    finally:
        session.close()
    assert PathModel.metadata["name"] == "path"


def test_a_goal_model_on_a_saved_map_against_the_baselines(live):
    status, saved = live.call("POST", "/api/custom/saved", NARROW_GAP)
    assert status == 201
    models = ["npz:goal24", "random", "zero", "path"]
    status, job = live.call("POST", "/api/eval", {"models": models, "map": saved["file"], "episodes": 3, "seed_start": 50000})
    assert status == 202, job
    view = finished(live, job)
    assert view["status"] == "done", view["error"]
    assert view["spec"]["map"] == saved["file"] and view["progress"] == {"done": 12, "total": 12}
    for m in models:
        r = view["results"][m]
        assert r["episodes"] == 3 and len(r["success_ci"]) == 2 and 0 <= r["success_ci"][0] <= r["success_ci"][1] <= 1
        assert [e["seed"] for e in view["episodes"][m]] == [50000, 50001, 50002]
    assert [c["b"] for c in view["comparisons"]] == ["random", "zero", "path"]
    assert all(c["seeds"] == 3 and len(c["diff_ci"]) == 2 for c in view["comparisons"])
    assert view["results"]["zero"]["success_rate"] == 0

    # Each seed is its own jittered map, and a replay re-runs it.
    a = live.call("GET", f"/api/eval/{job['id']}/episode?model=zero&seed=50000")[1]
    b = live.call("GET", f"/api/eval/{job['id']}/episode?model=zero&seed=50001")[1]
    assert a["outcome"] == view["episodes"]["zero"][0]["outcome"]
    assert a["scene"]["obstacles"] != b["scene"]["obstacles"]

    status, body = live.call("POST", "/api/eval", {"models": ["zero"], "map": "missing-0123abcd.json"})
    assert status == 404 and "map" in body["error"]


def test_a_map_without_other_vehicles_has_no_clearance_to_report(live):
    saved = live.call("POST", "/api/custom/saved", NARROW_GAP)[1]
    status, job = live.call("POST", "/api/eval", {"models": ["zero"], "map": saved["file"], "episodes": 2, "seed_start": 50000})
    assert status == 202, job
    view = finished(live, job)
    assert view["status"] == "done", view["error"]
    assert view["results"]["zero"]["min_clearance"] is None
    assert [e["min_clearance"] for e in view["episodes"]["zero"]] == [None, None]


def test_a_goal_model_at_the_junction_with_the_oracle(live):
    models = ["npz:goal36", "random", "zero", "oracle"]
    status, job = live.call("POST", "/api/eval", {"models": models, "traffic_level": 0, "episodes": 2, "seed_start": 50000})
    assert status == 202, job
    view = finished(live, job)
    assert view["status"] == "done", view["error"]
    assert all(view["results"][m]["episodes"] == 2 for m in models)
    assert view["results"]["oracle"]["success_rate"] == 1.0
    assert all("p_b_better" in c for c in view["comparisons"])
