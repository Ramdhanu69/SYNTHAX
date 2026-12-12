"""``scripts/benchmark_app.py`` with a tiny step count on a real server."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import benchmark_app  # noqa: E402


def test_all_three_sessions_are_timed(capsys):
    assert benchmark_app.main(["--steps", "12", "--json"]) == 0
    out = capsys.readouterr().out
    results = json.loads(out[out.index("{"):])  # PyBullet may print a build line first
    assert set(results) == {"junction", "custom map", "drone"}
    for name, r in results.items():
        assert r["steps"] == 12, name
        assert r["requests"] == 2 and r["resets"] == 0, name
        assert r["steps_per_second"] > 0 and r["median_latency_ms"] > 0, name
