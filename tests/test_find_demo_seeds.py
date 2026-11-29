"""scripts/find_demo_seeds.py and the playlist format (synthax.server.demo)."""

import copy
import json
import sys
from pathlib import Path

import pytest

from synthax.server.demo import PLAYLIST_PATH, PlaylistError, load_playlist, validate_playlist

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
from find_demo_seeds import caption, classify, main  # noqa: E402

ENTRY = {"scene": "junction", "seed": 40001, "traffic_level": 2, "category": "long_wait", "title": "Long wait", "caption": "Waits."}
PLAYLIST = {"format": "synthax-demo-playlist", "version": 1, "entries": [ENTRY]}


def episode(**kw):
    ep = {"seed": 1, "intent": "left", "success": True, "collided_with": None, "seconds": 9.0, "waited": 0.0, "min_clearance": 1.0}
    ep.update(kw)
    return ep


def test_classify_prefers_collision_then_close_call_then_long_wait():
    assert classify(episode(success=False, collided_with="bot2", min_clearance=0.0)) == "collision"
    assert classify(episode(min_clearance=0.25, waited=9.0)) == "close_call"
    assert classify(episode(waited=6.0)) == "long_wait"
    assert classify(episode()) == "clean"
    assert classify(episode(success=False)) is None  # a timeout


def test_captions_are_one_line():
    for category, ep in [("collision", episode(collided_with="wall")), ("close_call", episode(min_clearance=0.26)), ("long_wait", episode(waited=7.25)), ("clean", episode())]:
        text = caption(category, ep)
        assert "\n" not in text and "turns left" in text
    assert "0.26 m" in caption("close_call", episode(min_clearance=0.26))
    assert "7.2 s" in caption("long_wait", episode(waited=7.24))


def test_main_writes_a_valid_playlist(tmp_path):
    out = tmp_path / PLAYLIST_PATH
    assert main(["--first", "40000", "--count", "3", "--levels", "2", "--per-category", "2", "--out", str(out)]) == 0
    playlist = validate_playlist(json.loads(out.read_text(encoding="utf-8")))
    entries = playlist["entries"]
    assert 1 <= len(entries) <= 3
    for e in entries:
        assert e["scene"] == "junction" and e["traffic_level"] == 2 and 40000 <= e["seed"] < 40003
        assert str(e["seed"]) in e["title"]
    assert load_playlist(tmp_path) == playlist


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda p: p.update(format="other"), "format"),
        (lambda p: p.update(extra=1), "exactly the keys"),
        (lambda p: p["entries"][0].update(scene="file:corridor"), "scene"),
        (lambda p: p["entries"][0].update(seed=-1), "seed"),
        (lambda p: p["entries"][0].update(seed=True), "seed"),
        (lambda p: p["entries"][0].update(traffic_level=4), "traffic_level"),
        (lambda p: p["entries"][0].update(category="boring"), "category"),
        (lambda p: p["entries"][0].update(caption="two\nlines"), "caption"),
        (lambda p: p["entries"][0].update(title=""), "title"),
        (lambda p: p["entries"][0].pop("title"), "exactly the keys"),
    ],
)
def test_bad_playlists_are_refused(change, message):
    p = copy.deepcopy(PLAYLIST)
    change(p)
    with pytest.raises(PlaylistError, match=message):
        validate_playlist(p)


def test_missing_playlist_is_empty_and_broken_one_is_an_error(tmp_path):
    assert load_playlist(tmp_path)["entries"] == []
    assert load_playlist(None)["entries"] == []
    (tmp_path / PLAYLIST_PATH).parent.mkdir()
    (tmp_path / PLAYLIST_PATH).write_text("{", encoding="utf-8")
    with pytest.raises(PlaylistError, match="cannot be read"):
        load_playlist(tmp_path)


def test_the_committed_playlist_is_valid():
    playlist = load_playlist(Path(__file__).resolve().parent.parent / "scenes")
    assert playlist["entries"]
