"""scripts/evaluate_drone.py: the autopilot and random on the same seeded drone scenes."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import evaluate_drone  # noqa: E402


def test_a_small_evaluation(tmp_path, capsys):
    out = tmp_path / "eval.json"
    results = evaluate_drone.main(["--episodes", "3", "--scenes", "field_easy", "tunnel", "--out", str(out)])
    assert list(results) == ["field_easy/autopilot", "field_easy/random", "tunnel/autopilot", "tunnel/random"]
    for name, res in results.items():
        s = res["summary"]
        assert s["episodes"] == 3 and [e["seed"] for e in res["episodes"]] == [60000, 60001, 60002]
        assert sum(s[k]["count"] for k in evaluate_drone.OUTCOMES) == 3
        for k in evaluate_drone.OUTCOMES:
            lo, hi = s[k]["ci"]
            assert 0 <= lo <= s[k]["rate"] <= hi <= 1, (name, k)
    assert results["tunnel/autopilot"]["summary"]["success"]["count"] == 3
    assert results["tunnel/random"]["summary"]["success"]["count"] == 0
    printed = capsys.readouterr().out
    assert "| tunnel/autopilot | 3 | 100% [" in printed and "seeds 60000 to 60002" in printed
    assert json.loads(out.read_text(encoding="utf-8"))["seeds"] == [60000, 60002]


def test_a_model_on_scenes_and_stages(tmp_path, capsys):
    import numpy as np

    from synthax.drone.env import OBS_SIZE
    from synthax.models.numpy_mlp import NumpyMLP

    manifest = {"name": "climber", "env_id": "Synthax-Drone-v0", "source": "test", "obs_dim": OBS_SIZE, "action_dim": 4,
                "action_low": [-1.0] * 4, "action_high": [1.0] * 4, "obs_norm": None,
                "created": "2026-12-15T10:00:00+00:00"}
    path = tmp_path / "climber.npz"  # full thrust whatever it sees: straight into the ceiling
    NumpyMLP(manifest, [(np.zeros((OBS_SIZE, 4)), np.array([1.0, 0.0, 0.0, 0.0]))], "tanh").save(path)
    results = evaluate_drone.main(["--episodes", "5", "--scenes", "field_easy", "--model", str(path)])
    assert list(results) == ["field_easy/autopilot", "field_easy/random", "field_easy/model",
                             "stage b/model", "stage d1/model", "stage d2/model"]
    for name in ("field_easy/model", "stage b/model", "stage d2/model"):
        s = results[name]["summary"]
        assert s["episodes"] == 5 and s["collision"]["count"] == 5, name
        assert {e["collided_with"] for e in results[name]["episodes"]} == {"arena"}
    assert "| stage d1/model | 5 |" in capsys.readouterr().out


def test_a_missing_model_is_refused(tmp_path):
    import pytest

    with pytest.raises(SystemExit):
        evaluate_drone.main(["--episodes", "1", "--model", str(tmp_path / "none.npz")])
