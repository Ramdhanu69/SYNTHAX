"""The demo playlist: junction episodes worth showing, in ``scenes/demo/demo_playlist.json``
(a subfolder, so the scene listing and the scene-file checks never take it for a scene).

``{"format": "synthax-demo-playlist", "version": 1, "entries": [entry, ...]}``. An entry is
exactly ``{"scene": "junction", "seed": int, "traffic_level": 0 to 3, "category": one of
CATEGORIES, "title": str, "caption": str}``: the session is the ``junction`` generator
with ``params {"seed": seed, "traffic_level": traffic_level}``, environment seed ``seed``
and the ``oracle`` driver. ``scripts/find_demo_seeds.py`` writes it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PLAYLIST_PATH = "demo/demo_playlist.json"  # inside the scenes folder
FORMAT, VERSION = "synthax-demo-playlist", 1
CATEGORIES = ("clean", "close_call", "collision", "long_wait")
MAX_ENTRIES = 200
MAX_TEXT = 200
_KEYS = {"scene", "seed", "traffic_level", "category", "title", "caption"}


class PlaylistError(ValueError):
    """A playlist that does not have the format above."""


def _int(entry: dict, key: str, lo: int, hi: int, where: str) -> None:
    v = entry[key]
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise PlaylistError(f"{where}.{key}: expected an integer {lo} to {hi}, got {v!r}")


def validate_playlist(data: Any) -> dict[str, Any]:
    """Return ``data`` if it is a valid playlist; raise ``PlaylistError`` naming the first fault."""
    if not isinstance(data, dict) or set(data) != {"format", "version", "entries"}:
        raise PlaylistError("playlist: expected exactly the keys format, version and entries")
    if data["format"] != FORMAT or data["version"] != VERSION:
        raise PlaylistError(f"playlist: expected format {FORMAT!r} version {VERSION}")
    entries = data["entries"]
    if not isinstance(entries, list) or len(entries) > MAX_ENTRIES:
        raise PlaylistError(f"entries: expected a list of at most {MAX_ENTRIES}")
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(entry, dict) or set(entry) != _KEYS:
            raise PlaylistError(f"{where}: expected exactly the keys {', '.join(sorted(_KEYS))}")
        if entry["scene"] != "junction":
            raise PlaylistError(f"{where}.scene: expected 'junction'")
        _int(entry, "seed", 0, 2**31 - 1, where)
        _int(entry, "traffic_level", 0, 3, where)
        if entry["category"] not in CATEGORIES:
            raise PlaylistError(f"{where}.category: expected one of {', '.join(CATEGORIES)}")
        for key in ("title", "caption"):
            text = entry[key]
            if not isinstance(text, str) or not text or len(text) > MAX_TEXT or "\n" in text:
                raise PlaylistError(f"{where}.{key}: expected one line of 1 to {MAX_TEXT} characters")
    return data


def load_playlist(scenes_dir: str | Path | None) -> dict[str, Any]:
    """The folder's validated playlist, or an empty one when the file is missing."""
    path = Path(scenes_dir) / PLAYLIST_PATH if scenes_dir is not None else None
    if path is None or not path.is_file():
        return {"format": FORMAT, "version": VERSION, "entries": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise PlaylistError(f"{PLAYLIST_PATH}: cannot be read ({e})") from e
    return validate_playlist(data)
