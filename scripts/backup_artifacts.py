"""Zip the local artifacts that git does not hold, with a manifest of sizes and SHA-256 hashes.

python scripts/backup_artifacts.py [--out FOLDER]

Taken: all of models/, custom_maps/ and runs/goal_eval/, and the final files of every run in runs/ (no checkpoints,
TensorBoard folders or logs). ``restore_artifacts.py`` puts them back.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
FOLDERS = ("models", "custom_maps", "runs/goal_eval")
RUN_FILES = (
    "model.zip", "best_model.zip", "vecnormalize.pkl", "best_vecnormalize.pkl", "validation.csv", "config.json",
    "progress.jsonl", "worlds.json",
)
MANIFEST = "manifest.json"
CHUNK = 1 << 20  # bytes


def collect(root: Path) -> list[Path]:
    """The files to back up under ``root``, sorted."""
    files = {p for folder in FOLDERS for p in (root / folder).rglob("*") if p.is_file()}
    files.update(p for name in RUN_FILES for p in (root / "runs").glob(f"*/{name}") if p.is_file())
    return sorted(files)


def backup(root: Path, out: Path) -> tuple[Path, list[dict[str, Any]]]:
    """Write ``synthax-artifacts-<time>.zip`` into ``out``; returns its path and the manifest's file list."""
    files = collect(root)
    if not files:
        raise ValueError(f"nothing to back up under {root}")
    out.mkdir(parents=True, exist_ok=True)
    created = datetime.now()
    target = out / f"synthax-artifacts-{created:%Y%m%d-%H%M%S}.zip"
    if target.exists():
        raise FileExistsError(f"{target} already exists")
    part = target.with_suffix(".part")
    entries = []
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in files:
                name, digest, size = path.relative_to(root).as_posix(), hashlib.sha256(), 0
                with path.open("rb") as src, zf.open(name, "w", force_zip64=True) as dst:
                    while chunk := src.read(CHUNK):  # hash exactly the bytes that go into the zip
                        digest.update(chunk)
                        size += len(chunk)
                        dst.write(chunk)
                entries.append({"path": name, "size": size, "sha256": digest.hexdigest()})
            manifest = {"created": created.isoformat(timespec="seconds"), "files": entries}
            zf.writestr(MANIFEST, json.dumps(manifest, indent=1))
        part.rename(target)
    finally:
        part.unlink(missing_ok=True)
    return target, entries


def main(argv: list[str] | None = None, root: Path = REPO) -> int:
    parser = argparse.ArgumentParser(description="Zip models, maps, evaluations and the final files of every run.")
    parser.add_argument("--out", type=Path, help="folder for the zip (default: one level above the repository)")
    args = parser.parse_args(argv)
    try:
        target, entries = backup(root, args.out or root.parent)
    except (OSError, ValueError) as e:
        print(f"Backup failed: {e}", file=sys.stderr)
        return 1
    total = sum(e["size"] for e in entries)
    print(f"{len(entries)} files, {total / 1024**2:.1f} MiB -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
