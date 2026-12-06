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
