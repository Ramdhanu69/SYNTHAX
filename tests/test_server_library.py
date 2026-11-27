"""``synthax.server.library.SceneLibrary``."""

import shutil

import pytest

from synthax.scene import load_scene
from synthax.server.library import MAX_UPLOADS, LibraryError, SceneLibrary
from synthax.server.session import JunctionSpec


@pytest.fixture
def lib(tmp_path):
    for name in ("corridor", "two_rooms"):
        shutil.copy(f"scenes/{name}.json", tmp_path / f"{name}.json")
    (tmp_path / "broken.json").write_text("{")
    (tmp_path / "notes.txt").write_text("not a scene")
    return SceneLibrary(tmp_path)


def test_entries_list_files_generators_and_errors(lib):
    entries = {e["id"]: e for e in lib.entries()}
    assert list(entries) == ["file:broken", "file:corridor", "file:two_rooms", "level", "junction"]
    assert entries["file:corridor"]["obstacles"] == 2 and entries["file:corridor"]["ego"] == "diffdrive"
    assert "error" in entries["file:broken"]
    assert entries["junction"]["params"]["traffic_level"]["max"] == 3


def test_resolve_files_and_generators(lib):
    assert lib.resolve("file:corridor") == load_scene("scenes/corridor.json")
    assert lib.resolve("level", {"seed": 7}).name == "level_seed_7"
    assert lib.resolve("junction") == JunctionSpec(40000, 1, "left")
    assert lib.resolve("junction", {"seed": 5, "traffic_level": 3, "drive_side": "right"}) == JunctionSpec(5, 3, "right")


@pytest.mark.parametrize(
    "sid, params, message",
    [
        ("file:missing", None, "unknown id"),
        ("file:../scenes/corridor", None, "unknown id"),
        ("../corridor.json", None, "unknown id"),
        ("file:broken", None, "not valid JSON"),
        ("file:corridor", {"seed": 1}, "takes no parameters"),
        ("level", {"seed": -1}, "seed: must be"),
        ("level", {"seed": "7"}, "seed: expected an integer"),
        ("junction", {"traffic_level": 4}, "traffic_level: must be"),
        ("junction", {"drive_side": "up"}, "drive_side"),
        ("junction", {"lanes": 2}, "lanes: unknown parameter"),
        (7, None, "expected a string"),
        ("upload:nope", None, "no uploaded scene"),
    ],
)
def test_resolve_rejects(lib, sid, params, message):
    with pytest.raises(LibraryError, match=message):
        lib.resolve(sid, params)


def test_uploads_are_kept_and_capped(lib):
    scene = load_scene("scenes/corridor.json")
    for i in range(MAX_UPLOADS + 2):
        lib.add(f"u{i}", scene)
    assert lib.resolve(f"upload:u{MAX_UPLOADS + 1}") == scene
    with pytest.raises(LibraryError):
        lib.resolve("upload:u0")
    assert sum(e["kind"] == "upload" for e in lib.entries()) == MAX_UPLOADS


def test_no_folder():
    assert [e["id"] for e in SceneLibrary(None).entries()] == ["level", "junction"]
