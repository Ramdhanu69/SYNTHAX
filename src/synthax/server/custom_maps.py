"""Saved custom maps: editor documents as JSON files in one folder (default ``custom_maps/``).

Only valid documents are saved (``synthax.scene.custom.check_document``), under a name the
server makes from the map's name and a hash of the document (``<slug>-<8 hex>.json``), so
saving the same map twice keeps one file. Reading looks a name up in the folder listing
by exact match; nothing from a request is joined to a path.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from synthax.scene.custom import check_document

MAX_SAVED = 200  # files in the folder
MAX_DOCUMENT = 256 * 1024  # bytes of one request body or saved file
FILE_NAME = re.compile(r"[a-z0-9-]{1,60}\.json")


class MapError(ValueError):
    """A map that cannot be saved or read; ``status`` is the HTTP status to answer with."""

    def __init__(self, status: int, message: str, errors: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.errors = errors or []


def file_name(doc: dict[str, Any]) -> str:
    """``<slug of the name>-<first 8 hex of the canonical document's SHA-256>.json``."""
    canonical = json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False)
    slug = re.sub(r"[^a-z0-9]+", "-", str(doc.get("name", "")).lower()).strip("-")[:40] or "map"
    return f"{slug}-{hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:8]}.json"


def read_document(path: Path) -> dict[str, Any]:
    """The valid document in a saved map's file; ``MapError`` (400) when the file is damaged, however it got that way."""
    try:
        too_big = path.stat().st_size > MAX_DOCUMENT
        doc = None if too_big else json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as e:  # a file nested deeper than the parser allows raises RecursionError
        raise MapError(400, f"{path.name} is damaged: not readable JSON") from e
    if not isinstance(doc, dict):
        raise MapError(400, f"{path.name} is damaged: not a map document")
    problems = check_document(doc)
    if problems:
        raise MapError(400, f"{path.name} is damaged: {problems[0]['where']}: {problems[0]['message']}", problems)
    return doc


class CustomMaps:
    def __init__(self, folder: str | Path = "custom_maps") -> None:
        self.folder = Path(folder)

    def _files(self) -> dict[str, Path]:
        if not self.folder.is_dir():
            return {}
        return {p.name: p for p in self.folder.iterdir() if p.is_file() and FILE_NAME.fullmatch(p.name)}

    def entries(self) -> list[dict[str, Any]]:
        """``{"file", "name"}`` for every saved map, by file name; damaged files are skipped."""
        out = []
        for name, path in sorted(self._files().items()):
            try:
                out.append({"file": name, "name": read_document(path)["name"]})
            except MapError:
                continue
        return out

    def read(self, name: str) -> dict[str, Any]:
        files = self._files()
        if name not in files:
            raise MapError(404, "no such saved map")
        return read_document(files[name])

    def save(self, doc: Any) -> str:
        errors = check_document(doc)
        if errors:
            raise MapError(400, "the map has problems; fix them before saving", errors)
        name = file_name(doc)
        files = self._files()
        if name not in files and len(files) >= MAX_SAVED:
            raise MapError(409, f"too many saved maps (at most {MAX_SAVED}); delete some from {self.folder}")
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(json.dumps(doc, sort_keys=True, indent=1, allow_nan=False), encoding="utf-8")
        return name
