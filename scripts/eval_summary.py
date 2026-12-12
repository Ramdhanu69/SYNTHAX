"""Merge the goal-only evaluation files into one Markdown table and one CSV.

python scripts/eval_summary.py [--dir runs/goal_eval] [--out FOLDER]

Reads every ``*.json`` that ``evaluate_goal.py`` wrote and writes ``summary.md`` and ``summary.csv`` (by default next
to them). Success intervals are the recorded Wilson 95% intervals.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
POLICIES = ("model", "expert", "random", "zero")
FIELDS = (
    "map", "map_hash", "policy", "model", "episodes", "success", "success_low", "success_high", "collision",
    "timeout", "mean_steps",
)


def stem(path: str) -> str:
    """The file name without ``.json`` or ``.npz``; the recorded paths may use either slash."""
    return re.sub(r"\.(json|npz)$", "", re.split(r"[\\/]", path)[-1])


def rows_of(data: dict[str, Any]) -> list[dict[str, Any]]:
    model = stem(data["model"])
    names = {"model": model, "expert": data.get("expert") or "expert", "zero": "do nothing", "random": "random"}
    rows = []
    for key in POLICIES:
        result = data["results"].get(key)
        if result is None:
            continue
        low, high = result["success"]["wilson95"]
        rows.append({
            "map": stem(data["map"]), "map_hash": data.get("map_hash") or "", "policy": names[key], "model": model,
            "episodes": result["episodes"], "success": result["success"]["rate"], "success_low": low,
            "success_high": high, "collision": result["collision"]["rate"], "timeout": result["timeout"]["rate"],
            "mean_steps": result["mean_steps"],
        })
    return rows


def load(folder: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Every evaluation's rows, sorted by map, and the files that were not evaluations."""
    rows: list[dict[str, Any]] = []
    skipped = []
    for path in sorted(folder.glob("*.json")):
        try:
            rows += rows_of(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            skipped.append(path.name)
    return sorted(rows, key=lambda r: (r["map"], r["model"])), skipped


def markdown(rows: list[dict[str, Any]]) -> str:
    def percent(x: float) -> str:
        return f"{100 * x:.1f}%"

    lines = [
        "| Map | Policy | Model evaluation | Episodes | Success (95% interval) | Collision | Timeout | Mean steps |",
        "| --- | --- | --- | ---: | --- | ---: | ---: | ---: |",
    ]
    for r in rows:
        success = f"{percent(r['success'])} ({percent(r['success_low'])} to {percent(r['success_high'])})"
        lines.append(
            f"| {r['map']} | {r['policy']} | {r['model']} | {r['episodes']} | {success} | {percent(r['collision'])} "
            f"| {percent(r['timeout'])} | {r['mean_steps']:.0f} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Merge evaluation files into a Markdown table and a CSV.")
    parser.add_argument("--dir", type=Path, default=REPO / "runs" / "goal_eval", help="folder of evaluation JSON")
    parser.add_argument("--out", type=Path, help="folder for summary.md and summary.csv (default: --dir)")
    args = parser.parse_args(argv)
    rows, skipped = load(args.dir)
    for name in skipped:
        print(f"skipped {name}: not an evaluation file", file=sys.stderr)
    if not rows:
        print(f"No evaluations in {args.dir}", file=sys.stderr)
        return 1
    out = args.out or args.dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text(markdown(rows), encoding="utf-8")
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(markdown(rows))
    print(f"Written: {out / 'summary.md'} and {out / 'summary.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
