"""scripts/evaluate_goal.py: a model and the built-in baselines on the same seeded episodes."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

from synthax.models.adapter import now_iso
from synthax.models.numpy_mlp import NumpyMLP

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate_goal  # noqa: E402

STRAIGHT = {"size": [8, 4], "start": [1, 2, 0], "goal": [6, 2], "route": [[3.5, 2]]}


def straight_model(path: Path, obs_dim: int = 24) -> Path:
    """A one-layer model that always drives straight at 60% throttle."""
    manifest = {"name": "straight", "env_id": "Synthax-Goal-v0", "obs_dim": obs_dim, "action_dim": 2,
                "action_low": [-1.0, -1.0], "action_high": [1.0, 1.0], "obs_norm": None, "created": now_iso(),
                "source": "test"}
    NumpyMLP(manifest, [(np.zeros((obs_dim, 2)), np.array([0.0, 0.6]))], "tanh").save(path)
    return path


def run(tmp_path, *args):
    out = tmp_path / "eval.json"
    data = evaluate_goal.main([*args, "--out", str(out)])
    assert json.loads(out.read_text()) == json.loads(json.dumps(data))
    return data


def test_model_and_baselines_on_the_same_seeds(tmp_path):
    doc = tmp_path / "straight.json"
    doc.write_text(json.dumps(STRAIGHT))
    model = straight_model(tmp_path / "straight.npz")
    data = run(tmp_path, "--map", str(doc), "--model", str(model), "--episodes", "3", "--start-seed", "40000",
               "--jitter", "0")
    results = data["results"]
    assert list(results) == ["model", "random", "zero", "expert"] and data["expert"] == "path follower"
    assert results["model"]["success"]["count"] == 3 and results["expert"]["success"]["count"] == 3
    assert results["zero"]["timeout"]["count"] == 3
    for r in results.values():
        assert sum(r[k]["count"] for k in evaluate_goal.OUTCOMES) == r["episodes"] == 3
        for k in evaluate_goal.OUTCOMES:
            lo, hi = r[k]["wilson95"]
            assert 0.0 <= lo <= r[k]["rate"] <= hi <= 1.0
        assert r["mean_steps"] > 0
    for rows in data["episodes"].values():
        assert [row["seed"] for row in rows] == [40000, 40001, 40002]
    timeouts = {row["steps"] for row in data["episodes"]["zero"]}
    assert timeouts == {(10 + 3 * 5) * 30}


def test_baselines_are_repeatable_and_a_map_without_a_route_has_no_expert(tmp_path):
    doc = tmp_path / "no_route.json"
    doc.write_text(json.dumps({k: v for k, v in STRAIGHT.items() if k != "route"}))
    first = run(tmp_path, "--map", str(doc), "--episodes", "3")
    assert list(first["results"]) == ["random", "zero"] and first["expert"] is None
    second = run(tmp_path, "--map", str(doc), "--episodes", "3")
    assert first["episodes"] == second["episodes"]


def test_junction_expert_is_the_oracle(tmp_path):
    data = run(tmp_path, "--junction", "--episodes", "2", "--start-seed", "40000")
    assert data["expert"] == "junction oracle" and data["map_hash"] is None
    assert [row["traffic_level"] for row in data["episodes"]["expert"]] == [0, 1]
    assert data["results"]["expert"]["success"]["count"] == 2


def test_refuses_a_model_of_another_size(tmp_path):
    doc = tmp_path / "straight.json"
    doc.write_text(json.dumps(STRAIGHT))
    with pytest.raises(SystemExit, match="36 observation values"):
        evaluate_goal.main(["--map", str(doc), "--model", str(straight_model(tmp_path / "m.npz", 36)),
                            "--out", str(tmp_path / "x.json")])
