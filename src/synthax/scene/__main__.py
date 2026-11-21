"""``python -m synthax.scene validate|hash FILE`` and ``from-level --seed N --out FILE``."""

from __future__ import annotations

import argparse
import sys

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
    args = parser.parse_args(argv)

    try:
        if args.command == "from-level":
            from synthax.engine import generate_level

            from .convert import level_to_scene

            dump_scene(level_to_scene(generate_level(args.seed)), args.out)
            print(f"wrote {args.out}")
        elif args.command == "validate":
            scene = load_scene(args.file)
            print(f"ok: {scene.name or args.file}")
        else:
            print(scene_hash(load_scene(args.file)))
    except (SceneError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
