"""Write an HTML contact sheet of generated scenes: one inline SVG per seed, in a single offline file.

python scripts/scene_gallery.py junction [--count 12] [--start-seed 40000] [--traffic-level 1] [--out FILE.html]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from synthax.scene.io import scene_hash
from synthax.scene.scenarios.junction import generate_junction
from synthax.scene.scenarios.lane_change import generate_lane_change
from synthax.scene.scenarios.parking_lot import generate_parking_lot
from synthax.scene.svg_export import SVG_NS, scene_to_svg

REPO = Path(__file__).resolve().parents[1]
GENERATORS = ("junction", "parking_lot", "lane_change")
DEV_SEED = 40000  # the scene development range
STYLE = (
    "body{font-family:sans-serif;margin:20px;background:#fff;color:#1e293b}"
    "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}"
    "figure{margin:0;padding:8px;border:1px solid #cbd5e1;border-radius:6px}"
    "svg{width:100%;height:auto;max-height:70vh}figcaption{font-size:13px;margin-top:6px}"
)


def figure(generator: str, seed: int, traffic_level: int) -> str:
    if generator == "junction":
        scene, extra = generate_junction(seed, traffic_level), f", traffic level {traffic_level}"
    else:
        scene, extra = {"parking_lot": generate_parking_lot, "lane_change": generate_lane_change}[generator](seed), ""
    svg = scene_to_svg(scene)
    svg = svg[svg.index("<svg"):].replace(f' xmlns="{SVG_NS}"', "", 1)  # inline SVG needs no namespace URL
    return f"<figure>{svg}<figcaption>seed {seed}{extra}, hash {scene_hash(scene)[:12]}</figcaption></figure>"


def gallery(generator: str, count: int, start_seed: int, traffic_level: int = 1) -> str:
    title = f"SYNTHAX {generator}: seeds {start_seed} to {start_seed + count - 1}"
    figures = "\n".join(figure(generator, seed, traffic_level) for seed in range(start_seed, start_seed + count))
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"/>'
        f"<title>{title}</title><style>{STYLE}</style></head>\n"
        f"<body><h1>{title}</h1>\n<main>\n{figures}\n</main></body></html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write an HTML contact sheet of generated scenes.")
    parser.add_argument("generator", choices=GENERATORS)
    parser.add_argument("--count", type=int, default=12, help="number of seeds, 1 to 200 (default: 12)")
    parser.add_argument("--start-seed", type=int, default=DEV_SEED, help=f"first seed (default: {DEV_SEED})")
    parser.add_argument("--traffic-level", type=int, choices=range(4), default=1, help="junction only (default: 1)")
    parser.add_argument("--out", type=Path, help="HTML file (default: runs/gallery_<generator>.html)")
    args = parser.parse_args(argv)
    if not 1 <= args.count <= 200 or args.start_seed < 0:
        parser.error("--count must be 1 to 200 and --start-seed must not be negative")
    out = args.out or REPO / "runs" / f"gallery_{args.generator}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(gallery(args.generator, args.count, args.start_seed, args.traffic_level), encoding="utf-8")
    print(f"Written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
