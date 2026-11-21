"""Write the Phase 5 report card from the ten runs/<name>/worlds.json files.

    python scripts/phase5_report.py

Writes docs/report.md and docs/report.json and prints the terminal report card. In an
existing docs/report.md, the text from the "## Conclusion" heading onward is kept.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

from synthax.eval import build_report, render

GROUPS = {"A": ["model_a_v4"] + [f"model_a_s{s}" for s in range(1, 5)], "B": [f"model_b_s{s}" for s in range(5)]}
CONCLUSION = "\n## Conclusion"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", default="runs")
    parser.add_argument("--md", default="docs/report.md")
    parser.add_argument("--json", default="docs/report.json")
    args = parser.parse_args(argv)

    paths = {name: Path(args.runs_dir) / name / "worlds.json" for names in GROUPS.values() for name in names}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        print(f"missing: {missing}")
        return 1
    data = {name: json.loads(p.read_text(encoding="utf-8")) for name, p in paths.items()}
    report = build_report({name: (g, data[name]) for g, names in GROUPS.items() for name in names})
    first = data[GROUPS["A"][0]]
    report["inputs"] = {
        name: {"model": d["model"], "vecnormalize": d["vecnormalize"], "seconds": d["seconds"]} for name, d in data.items()
    }
    report.update(
        generated=datetime.date.today().isoformat(),
        levels=first["levels"],
        curve_levels=first["curve_levels"],
        hrp_effects=first["hrp_effects"],
        machine=first["machine"],
        versions=first["versions"],
    )

    notes = [
        "",
        "## Setup",
        "",
        f"Generated {report['generated']} by `scripts/phase5_report.py`. Worlds D, R, E, HRP on levels "
        f"{report['levels'][0]} to {report['levels'][1]}; extra curve points on {report['curve_levels'][0]} to "
        f"{report['curve_levels'][1]}; environment seed = level seed, so both models face identical episodes. "
        f"HRP effects: {report['hrp_effects']}. Definitions: `docs/evaluation.md`.",
        "",
        "Honesty note: Model A seed 0 (`model_a_v4`) is the configuration that was tuned on, which favours "
        "Model A slightly.",
        "",
        f"Machine: {report['machine']}. Software: {', '.join(f'{k} {v}' for k, v in report['versions'].items())}.",
        "",
    ]
    md_path = Path(args.md)
    kept = ""
    if md_path.exists() and CONCLUSION in (old := md_path.read_text(encoding="utf-8")):
        kept = old[old.index(CONCLUSION):]
    md_path.write_text(render(report, markdown=True) + "\n".join(notes) + kept, encoding="utf-8")
    Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(render(report, markdown=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
