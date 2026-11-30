"""Validate every JSON scene file in a directory and print a summary table."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from synthax.scene import SceneError, load_scene


def _default_scenes_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "scenes"


def validate_directory(directory: Path) -> list[tuple[str, bool, str]]:
    """Validate all top-level ``*.json`` files in ``directory``."""
    results: list[tuple[str, bool, str]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            scene = load_scene(path)
            detail = (
                f"{scene.name or '<unnamed>'} "
                f"(obstacles={len(scene.obstacles)}, actors={len(scene.actors)})"
            )
            results.append((path.name, True, detail))
        except (SceneError, OSError) as exc:
            results.append((path.name, False, str(exc)))
    return results


def _format_table(rows: list[tuple[str, bool, str]]) -> str:
    if not rows:
        return "No scene JSON files found."
    name_w = max(len("File"), *(len(r[0]) for r in rows))
    status_w = len("Status")
    lines = [
        f"{'File':<{name_w}}  {'Status':<{status_w}}  Detail",
        f"{'-' * name_w}  {'-' * status_w}  {'-' * 6}",
    ]
    for name, ok, detail in rows:
        status = "OK" if ok else "FAIL"
        lines.append(f"{name:<{name_w}}  {status:<{status_w}}  {detail}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate scene JSON files.")
    parser.add_argument(
        "--dir",
        type=Path,
        default=_default_scenes_dir(),
        help="Directory containing scene JSON files (default: scenes/).",
    )
    args = parser.parse_args(argv)
    rows = validate_directory(args.dir)
    print(_format_table(rows))
    if not rows or any(not ok for _, ok, _ in rows):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
