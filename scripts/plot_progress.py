"""Draw a training run's ``progress.jsonl`` as a standalone SVG learning curve (standard library only).

python scripts/plot_progress.py runs/goal_gap_s0 [--out curve.svg]

Success, collision and timeout rates against training steps; a dashed line marks each change of curriculum stage.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SERIES = (("success", "#009e73"), ("collision", "#d55e00"), ("timeout", "#0072b2"))
WIDTH, HEIGHT = 900, 450
LEFT, RIGHT, TOP, BOTTOM = 60, 40, 90, 50  # plot margins, px
LABEL_GAP, LABEL_ROW = 22, 13  # px: stage names closer than the gap go one row up


def read_rows(path: Path) -> list[dict[str, Any]]:
    """The lines with a step number; a half-written last line of a running training is ignored."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and isinstance(row.get("step"), (int, float)):
            rows.append(row)
    return rows


def stage_changes(rows: list[dict[str, Any]]) -> list[tuple[float, str]]:
    """(step, new stage) wherever the stage differs from the line before."""
    staged = [r for r in rows if r.get("stage") is not None]
    return [(now["step"], str(now["stage"])) for before, now in zip(staged, staged[1:]) if now["stage"] != before["stage"]]


def render(rows: list[dict[str, Any]], title: str) -> str:
    if not rows:
        raise ValueError("no progress lines to draw")
    last = max(r["step"] for r in rows) or 1
    plot_w, plot_h = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM

    def x(step: float) -> str:
        return f"{LEFT + plot_w * step / last:.1f}"

    def y(rate: float) -> str:
        return f"{TOP + plot_h * (1 - rate):.1f}"

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" '
        'font-family="sans-serif" font-size="12" fill="#222">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#fff"/>',
        f'<text x="{LEFT}" y="22" font-size="15">{escape(title)}</text>',
    ]
    for i in range(5):
        rate, step = i / 4, last * i / 4
        out.append(f'<line x1="{LEFT}" y1="{y(rate)}" x2="{WIDTH - RIGHT}" y2="{y(rate)}" stroke="#ddd"/>')
        out.append(f'<text x="{LEFT - 8}" y="{y(rate)}" dy="4" text-anchor="end">{int(100 * rate)}%</text>')
        out.append(f'<text x="{x(step)}" y="{HEIGHT - BOTTOM + 18}" text-anchor="middle">{step:,.0f}</text>')
    out.append(f'<text x="{LEFT + plot_w / 2}" y="{HEIGHT - 10}" text-anchor="middle">training steps</text>')
    used: list[float] = []  # the x of the last stage name in each row
    for step, stage in stage_changes(rows):
        px = float(x(step))
        row = next((i for i, before in enumerate(used) if px - before >= LABEL_GAP), len(used))
        used[row:row + 1] = [px]
        label_y = TOP - 5 - LABEL_ROW * row
        out.append(
            f'<line class="stage" x1="{x(step)}" y1="{label_y + 3}" x2="{x(step)}" y2="{HEIGHT - BOTTOM}" '
            'stroke="#888" stroke-dasharray="4 3"/>'
        )
        out.append(f'<text x="{x(step)}" y="{label_y}" text-anchor="middle">{escape(stage)}</text>')
    for i, (name, colour) in enumerate(SERIES):
        points = " ".join(f"{x(r['step'])},{y(r[name])}" for r in rows if isinstance(r.get(name), (int, float)))
        out.append(f'<polyline class="{name}" points="{points}" fill="none" stroke="{colour}" stroke-width="1.8"/>')
        out.append(f'<rect x="{WIDTH - 300 + 100 * i}" y="12" width="14" height="4" fill="{colour}"/>')
        out.append(f'<text x="{WIDTH - 280 + 100 * i}" y="18">{name}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw a run's learning curve as SVG.")
    parser.add_argument("run", type=Path, help="a run folder or a progress.jsonl file")
    parser.add_argument("--out", type=Path, help="SVG to write (default: progress.svg beside the input)")
    args = parser.parse_args(argv)
    source = args.run / "progress.jsonl" if args.run.is_dir() else args.run
    target = args.out or source.with_name("progress.svg")
    try:
        svg = render(read_rows(source), source.resolve().parent.name)
        target.write_text(svg, encoding="utf-8")
    except (OSError, ValueError) as e:
        print(f"Cannot draw {source}: {e}", file=sys.stderr)
        return 1
    print(f"Written: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
