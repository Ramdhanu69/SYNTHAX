"""``python -m synthax.scene validate|hash FILE``, ``from-level --seed N --out FILE`` and
``from-image IMG.png --width-m W --out FILE [--invert] [--min-gap M] [--name NAME]``."""

from __future__ import annotations

import argparse
import sys

from .imaging.png import PngError
from .io import dump_scene, load_scene, scene_hash
from .schema import SceneError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m synthax.scene")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", help="check a scene file").add_argument("file")
    sub.add_parser("hash", help="print the SHA-256 of a scene's canonical form").add_argument("file")
    from_level = sub.add_parser("from-level", help="write the scene of a generated level")
    from_level.add_argument("--seed", type=int, required=True)
    from_level.add_argument("--out", required=True)
    from_image = sub.add_parser("from-image", help="import a top-down PNG plan as a scene")
    from_image.add_argument("image")
    from_image.add_argument("--width-m", type=float, required=True, help="width of the image in metres")
    from_image.add_argument("--out", required=True)
    from_image.add_argument("--invert", action="store_true", help="light pixels are obstacles")
    from_image.add_argument("--min-gap", type=float, default=None, help="drop obstacle slivers thinner than this (m)")
    from_image.add_argument("--name", default="", help="scene name (default: the image file name)")
    args = parser.parse_args(argv)

    try:
        if args.command == "from-level":
            from synthax.engine import generate_level

            from .convert import level_to_scene

            dump_scene(level_to_scene(generate_level(args.seed)), args.out)
            print(f"wrote {args.out}")
        elif args.command == "from-image":
            from pathlib import Path

            from .imaging.fromimage import scene_from_image

            scene = scene_from_image(
                args.image,
                args.width_m,
                name=args.name or Path(args.image).stem,
                dark_is_obstacle=not args.invert,
                min_gap=args.min_gap,
            )
            dump_scene(scene, args.out)
            print(f"wrote {args.out}: {len(scene.obstacles)} obstacles")
        elif args.command == "validate":
            scene = load_scene(args.file)
            print(f"ok: {scene.name or args.file}")
        else:
            print(scene_hash(load_scene(args.file)))
    except (SceneError, PngError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
