"""Restore a ``backup_artifacts.py`` zip into the repository.

python scripts/restore_artifacts.py ARCHIVE.zip [--force]

Every name and every hash is checked before anything is written. Only paths under models/, custom_maps/ and runs/
are accepted, and existing files are kept unless ``--force`` is given.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
ALLOWED = ("models/", "custom_maps/", "runs/")
MANIFEST = "manifest.json"
CHUNK = 1 << 20  # bytes


class RestoreError(Exception):
    """The archive is not one that can be restored safely."""


def safe_name(name: str) -> bool:
    """A plain relative path inside an allowed folder. Windows drops trailing dots and spaces, so none are allowed."""
    if not name.startswith(ALLOWED) or any(c in name for c in '\\:\0'):
        return False
    return all(part and not part.endswith((".", " ")) for part in name.split("/"))


def verify(zf: zipfile.ZipFile) -> list[dict[str, Any]]:
    """The manifest's file list, after checking every name, size and hash against the zip."""
    names = zf.namelist()
    try:
        entries = json.loads(zf.read(MANIFEST))["files"]
        listed = [e["path"] for e in entries]
        if not all(isinstance(p, str) for p in listed):
            raise TypeError("a path is not text")
    except (KeyError, TypeError, ValueError) as e:
        raise RestoreError(f"no usable {MANIFEST}: {e}") from e
    bad = [p for p in listed if not safe_name(p)]
    if bad:
        raise RestoreError(f"unsafe path in the archive: {bad[0]!r}")
    if len({p.lower() for p in listed}) != len(listed) or sorted(names) != sorted([*listed, MANIFEST]):
        raise RestoreError("the zip's files and the manifest do not match")
    for entry in entries:
        digest, size = hashlib.sha256(), 0
        with zf.open(entry["path"]) as src:
            while chunk := src.read(CHUNK):
                digest.update(chunk)
                size += len(chunk)
        if size != entry.get("size") or digest.hexdigest() != entry.get("sha256"):
            raise RestoreError(f"{entry['path']} does not match its recorded hash")
    return entries


def restore(archive: Path, root: Path, force: bool = False) -> tuple[list[str], list[str]]:
    """Restore ``archive`` under ``root``; returns the paths written and the existing ones kept."""
    written: list[str] = []
    kept: list[str] = []
    with zipfile.ZipFile(archive) as zf:
        for entry in verify(zf):
            name = entry["path"]
            target = root / name
            if target.exists() and not force:
                kept.append(name)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(target.name + ".restore-part")
            try:
                with zf.open(name) as src, part.open("wb") as dst:
                    shutil.copyfileobj(src, dst, CHUNK)
                os.replace(part, target)
            finally:
                part.unlink(missing_ok=True)
            written.append(name)
    return written, kept


def main(argv: list[str] | None = None, root: Path = REPO) -> int:
    parser = argparse.ArgumentParser(description="Restore a backup zip into the repository.")
    parser.add_argument("archive", type=Path, help="a zip made by backup_artifacts.py")
    parser.add_argument("--force", action="store_true", help="overwrite files that already exist")
    args = parser.parse_args(argv)
    try:
        written, kept = restore(args.archive, root, args.force)
    except (RestoreError, OSError, zipfile.BadZipFile) as e:
        print(f"Restore failed: {e}", file=sys.stderr)
        return 1
    print(f"{len(written)} files restored, {len(kept)} existing files kept{'' if not kept else ' (--force overwrites)'}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
