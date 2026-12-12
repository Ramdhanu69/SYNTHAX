"""List every ``.npz`` model in models/ with what is known about it.

python scripts/list_models.py [--models FOLDER] [--json]

Steps and map hash come from the ``<name>.json`` record that training writes beside its export, when there is one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from synthax.models.numpy_mlp import load_mlp

REPO = Path(__file__).resolve().parents[1]
COLUMNS = ("name", "environment", "obs", "steps", "map hash", "size")


def record_of(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def describe(path: Path) -> dict[str, Any]:
    record = record_of(path)
    row: dict[str, Any] = {
        "name": path.stem, "env_id": None, "obs_dim": None, "steps": record.get("steps"),
        "map_hash": record.get("map_hash"), "bytes": path.stat().st_size, "error": None,
    }
    try:
        manifest = load_mlp(path).manifest
        row.update(env_id=manifest["env_id"], obs_dim=manifest["obs_dim"])
    except Exception as e:  # a damaged file is listed, not fatal
        row["error"] = " ".join(str(e).split())
    return row


def table(rows: list[dict[str, Any]]) -> str:
    def text(value: Any) -> str:
        return "-" if value is None else str(value)

    cells = [COLUMNS] + [
        (
            r["name"], text(r["env_id"]) if r["error"] is None else "INVALID", text(r["obs_dim"]), text(r["steps"]),
            text(r["map_hash"])[:12], f"{r['bytes'] / 1024:.1f} KiB",
        )
        for r in rows
    ]
    widths = [max(len(row[i]) for row in cells) for i in range(len(COLUMNS))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(row, widths)).rstrip() for row in cells]
    lines += [f"\n{r['name']}: {r['error']}" for r in rows if r["error"] is not None]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="List the models in models/.")
    parser.add_argument("--models", type=Path, default=REPO / "models", help="folder to list (default: models/)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)
    rows = [describe(p) for p in sorted(args.models.glob("*.npz")) if p.is_file()]
    if args.json:
        print(json.dumps(rows, indent=1))
    else:
        print(table(rows) if rows else f"No .npz models in {args.models}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
