"""Phase 5 evaluation library: worlds, scores, tests and report rendering, on synthetic inputs."""

import json
import math

import numpy as np
import pytest

from synthax.eval import (
    CURVE_K,
    CURVE_SOURCE,
    bootstrap_diff_ci,
    build_report,
    cliffs_delta,
    extrapolation_auc,
    mann_whitney_u,
    permutation_p,
    reality_gap,
    render,
    settings,
    wilson,
    world_config,
)


def test_world_configs():
    assert world_config("D").randomization is None and world_config("D").hidden_effects is None
    assert world_config("R").randomization.scale_k == 1.0 and world_config("R").hidden_effects is None
    assert world_config("E").randomization.scale_k == 3.0
    hrp = world_config("HRP")
    assert hrp.randomization is None and hrp.hidden_effects is not None
    assert world_config("k=2.5").randomization.scale_k == 2.5
    with pytest.raises(ValueError):
        world_config("X")


def test_curve_has_seven_points_and_reuses_worlds():
    assert CURVE_K == (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0)
    assert (CURVE_SOURCE[0.0], CURVE_SOURCE[1.0], CURVE_SOURCE[3.0]) == ("D", "R", "E")
    runs = settings(range(30000, 31000), range(30000, 30500))
    assert [s for s, _ in runs] == ["D", "R", "E", "HRP", "k=0.5", "k=1.5", "k=2.0", "k=2.5"]
    assert runs[0][1] == range(30000, 31000) and runs[-1][1] == range(30000, 30500)


def test_wilson_matches_known_value():
    lo, hi = wilson(808, 1000)
    assert (round(lo, 3), round(hi, 3)) == (0.782, 0.831)


def test_reality_gap():
    assert reality_gap(0.8, 0.6) == pytest.approx(0.25)
    assert reality_gap(0.0, 0.0) is None


def test_auc_constant_and_linear():
    assert extrapolation_auc(CURVE_K, [0.8] * 7) == pytest.approx(0.8)
    assert extrapolation_auc(CURVE_K, [1 - k / 3 for k in CURVE_K]) == pytest.approx(0.5)


def test_permutation_complete_separation():
    a, b = [0.1, 0.2, 0.3, 0.4, 0.5], [0.6, 0.7, 0.8, 0.9, 1.0]
    assert mann_whitney_u(b, a) == 25
    assert permutation_p(a, b) == pytest.approx(1 / 252)
    assert permutation_p(b, a) == 1.0  # wrong direction: every split is at least as large
    assert cliffs_delta(a, b) == 1.0 and cliffs_delta(b, a) == -1.0


def test_permutation_identical_groups_and_ties():
    same = [0.5] * 5
    assert mann_whitney_u(same, same) == 12.5
    assert permutation_p(same, same) == 1.0
    assert cliffs_delta(same, same) == 0.0


def test_permutation_against_scipy():
    scipy_stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(1)
    for _ in range(5):
        a, b = rng.random(5).tolist(), rng.random(5).tolist()
        ref = scipy_stats.mannwhitneyu(b, a, alternative="greater", method="exact").pvalue
        assert permutation_p(a, b) == pytest.approx(ref)


def test_bootstrap_interval():
    lo, hi = bootstrap_diff_ci([0.5] * 5, [0.7] * 5)
    assert lo == pytest.approx(0.2) and hi == pytest.approx(0.2)
    lo, hi = bootstrap_diff_ci([0.1, 0.2, 0.3, 0.4, 0.5], [0.6, 0.7, 0.8, 0.9, 1.0])
    assert lo < 0.5 < hi and lo > 0


def worlds_json(rate_by_world: dict[str, float], n: int = 20) -> dict:
    """Synthetic ``worlds.json``: the first ``round(rate * n)`` levels of each setting succeed."""
    episodes = []
    for setting, levels in settings(range(30000, 30000 + n), range(30000, 30000 + n // 2)):
        rate = rate_by_world.get(setting, rate_by_world["D"])
        for i, seed in enumerate(levels):
            outcome = "success" if i < round(rate * len(levels)) else "collision"
            episodes.append({"world": setting, "level_seed": seed, "param_seed": seed, "outcome": outcome,
                             "steps": 100, "return": 1.0})
    return {"levels": [30000, 30000 + n - 1], "curve_levels": [30000, 30000 + n // 2 - 1], "episodes": episodes}


def test_report_end_to_end():
    models = {}
    for i in range(5):
        models[f"a{i}"] = ("A", worlds_json({"D": 0.8, "R": 0.6, "E": 0.4, "HRP": 0.3 + 0.01 * i}))
        models[f"b{i}"] = ("B", worlds_json({"D": 0.8, "R": 0.8, "E": 0.6, "HRP": 0.6 + 0.01 * i}))
    report = build_report(models)
    assert report["seeds"] == {"A": 5, "B": 5}
    assert report["models"]["a0"]["worlds"]["HRP"]["rate"] == pytest.approx(0.3)
    assert report["models"]["a0"]["RGS"] == pytest.approx((0.8 - 0.3) / 0.8)
    t = report["tests"]["HRP"]
    assert t["p"] == pytest.approx(1 / 252) and t["significant"] and t["cliffs_delta"] == 1.0
    assert t["diff"] == pytest.approx(0.3)
    assert report["tests"]["D"]["p"] == 1.0 and not report["tests"]["D"]["significant"]
    assert report["tests"]["RGS"]["p"] == pytest.approx(1 / 252)  # lower is better: B's gap is smaller
    assert len(report["curve"]["A"]) == 7
    json.dumps(report)  # serializable
    md, term = render(report, markdown=True), render(report, markdown=False)
    assert "| HRP |" in md and "significantly better" in md
    assert "REPORT CARD" in term and "|" not in term


def test_report_rgs_na_when_default_success_is_zero():
    models = {f"a{i}": ("A", worlds_json({"D": 0.0, "HRP": 0.0})) for i in range(2)}
    models.update({f"b{i}": ("B", worlds_json({"D": 0.5, "HRP": 0.5})) for i in range(2)})
    report = build_report(models)
    assert report["models"]["a0"]["RGS"] is None
    assert report["tests"]["RGS"] is None and report["groups"]["RGS"]["A"] is None
    assert "n/a" in render(report, markdown=True)
    assert not math.isnan(report["tests"]["HRP"]["p"])
