"""Per-model metrics from evaluation episodes, the A-versus-B comparison, and its rendering."""

from __future__ import annotations

import statistics

from .stats import bootstrap_diff_ci, bootstrap_mean_ci, cliffs_delta, extrapolation_auc, permutation_p, reality_gap, wilson
from .worlds import CURVE_K, CURVE_SOURCE, WORLDS

PRIMARY = "HRP"
ALPHA = 0.05
# (metric, higher is better); the first is the primary metric.
METRICS = (("HRP", True), ("RGS", False), ("AUC", True), ("E", True), ("R", True), ("D", True))


def model_metrics(data: dict) -> dict:
    """Success per world (with Wilson interval), the curve, Reality Gap Score and AUC for one ``worlds.json``."""
    episodes = data["episodes"]
    worlds = {}
    for w in WORLDS:
        sel = [e for e in episodes if e["world"] == w]
        s = sum(e["outcome"] == "success" for e in sel)
        worlds[w] = {
            "success": s,
            "collision": sum(e["outcome"] == "collision" for e in sel),
            "episodes": len(sel),
            "rate": s / len(sel),
            "ci95": wilson(s, len(sel)),
        }
    lo, hi = data["curve_levels"]
    curve = []
    for k in CURVE_K:
        sel = [e for e in episodes if e["world"] == CURVE_SOURCE[k] and lo <= e["level_seed"] <= hi]
        curve.append(sum(e["outcome"] == "success" for e in sel) / len(sel))
    return {
        "worlds": worlds,
        "curve": curve,
        "RGS": reality_gap(worlds["D"]["rate"], worlds["HRP"]["rate"]),
        "AUC": extrapolation_auc(CURVE_K, curve),
    }


def _value(metrics: dict, name: str) -> float | None:
    return metrics["worlds"][name]["rate"] if name in WORLDS else metrics[name]


def compare(a: list[float], b: list[float], higher_better: bool) -> dict:
    """One-sided exact permutation test (B better), bootstrap interval of mean(B) - mean(A), Cliff's delta."""
    sign = 1.0 if higher_better else -1.0
    p = permutation_p([sign * x for x in a], [sign * x for x in b])
    return {
        "p": p,
        "significant": p < ALPHA,
        "diff": statistics.mean(b) - statistics.mean(a),
        "diff_ci95": bootstrap_diff_ci(a, b),
        "cliffs_delta": cliffs_delta(a, b),
    }


def build_report(models: dict[str, tuple[str, dict]]) -> dict:
    """``models`` maps a model name to (group "A" or "B", its ``worlds.json``)."""
    per_model = {name: {"group": g, **model_metrics(data)} for name, (g, data) in models.items()}
    groups, tests = {}, {}
    for metric, higher_better in METRICS:
        vals = {g: [_value(m, metric) for m in per_model.values() if m["group"] == g] for g in ("A", "B")}
        groups[metric] = {
            g: None if None in v else {"mean": statistics.mean(v), "ci95": bootstrap_mean_ci(v), "values": v}
            for g, v in vals.items()
        }
        tests[metric] = None if None in vals["A"] + vals["B"] else compare(vals["A"], vals["B"], higher_better)
    curve = {
        g: [statistics.mean(m["curve"][i] for m in per_model.values() if m["group"] == g) for i in range(len(CURVE_K))]
        for g in ("A", "B")
    }
    return {
        "primary_metric": PRIMARY,
        "alpha": ALPHA,
        "seeds": {g: sum(m["group"] == g for m in per_model.values()) for g in ("A", "B")},
        "models": per_model,
        "groups": groups,
        "curve_k": list(CURVE_K),
        "curve": curve,
        "tests": tests,
    }


def _fmt(metric: str, x: float | None) -> str:
    if x is None:
        return "n/a"
    return f"{x:.1%}" if metric in WORLDS else f"{x:.3f}"


def _table(headers: list[str], rows: list[list[str]], markdown: bool) -> list[str]:
    if markdown:
        return ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |",
                *("| " + " | ".join(r) + " |" for r in rows)]
    widths = [max(len(str(c)) for c in col) for col in zip(headers, *rows)]
    return ["  ".join(str(c).ljust(w) for c, w in zip(r, widths)) for r in [headers, *rows]]


def primary_sentence(report: dict) -> str:
    t = report["tests"][PRIMARY]
    g = report["groups"][PRIMARY]
    if t is None:
        return "Primary test not computable (a metric is n/a)."
    lo, hi = t["diff_ci95"]
    verdict = "significantly better than" if t["significant"] else "not significantly better than"
    return (
        f"Success in HRP: Model B {g['B']['mean']:.1%} against Model A {g['A']['mean']:.1%} "
        f"({report['seeds']['B']} vs {report['seeds']['A']} training seeds); B is {verdict} A at the "
        f"{report['alpha']} level (one-sided exact permutation p = {t['p']:.4f}, difference "
        f"{t['diff']:+.1%}, bootstrap 95% interval {lo:+.1%} to {hi:+.1%}, Cliff's delta {t['cliffs_delta']:+.2f})."
    )


def render(report: dict, markdown: bool) -> str:
    """The report card as Markdown (``markdown=True``) or plain terminal text."""
    head = (lambda s: ["", f"## {s}", ""]) if markdown else (lambda s: ["", s.upper(), ""])
    names = [m for m, _ in METRICS]
    model_rows = [[n, m["group"], *(_fmt(x, _value(m, x)) for x in names)] for n, m in report["models"].items()]

    def group_cell(metric: str, g: str) -> str:
        v = report["groups"][metric][g]
        if v is None:
            return "n/a"
        return f"{_fmt(metric, v['mean'])} ({_fmt(metric, v['ci95'][0])} to {_fmt(metric, v['ci95'][1])})"

    test_rows = []
    for metric, higher in METRICS:
        t = report["tests"][metric]
        if t is None:
            test_rows.append([metric, "higher" if higher else "lower", "n/a", "n/a", "n/a", "n/a"])
            continue
        lo, hi = t["diff_ci95"]
        pct = metric in WORLDS
        diff = f"{t['diff']:+.1%} ({lo:+.1%} to {hi:+.1%})" if pct else f"{t['diff']:+.3f} ({lo:+.3f} to {hi:+.3f})"
        test_rows.append([metric, "higher" if higher else "lower", f"{t['p']:.4f}", diff,
                          f"{t['cliffs_delta']:+.2f}", "yes" if t["significant"] else "no"])
    curve_rows = [[f"{k:g}", f"{report['curve']['A'][i]:.1%}", f"{report['curve']['B'][i]:.1%}"]
                  for i, k in enumerate(report["curve_k"])]
    lines = ["# Phase 5 report: Model A against Model B" if markdown else "SYNTHAX PHASE 5 REPORT CARD"]
    lines += head("Primary result") + [primary_sentence(report)]
    lines += head("Per model") + _table(["Model", "Group", "D", "R", "E", "HRP", "RGS", "AUC"],
                                         [[r[0], r[1], r[7], r[6], r[5], r[2], r[3], r[4]] for r in model_rows],
                                         markdown)
    lines += head("Group means (bootstrap 95% interval over training seeds)") + _table(
        ["Metric", "Model A", "Model B"], [[m, group_cell(m, "A"), group_cell(m, "B")] for m in names], markdown)
    lines += head("Extrapolation curve (mean success over training seeds)") + _table(
        ["k", "Model A", "Model B"], curve_rows, markdown)
    lines += head("Tests (one-sided, B better; difference is B - A)") + _table(
        ["Metric", "Better", "p", "Difference (95% interval)", "Cliff's delta", f"p < {report['alpha']}"],
        test_rows, markdown)
    return "\n".join(lines) + "\n"
