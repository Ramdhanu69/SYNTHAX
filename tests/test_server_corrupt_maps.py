"""Damaged files in custom_maps/ never break the saved-maps list, nor the routes that open a map by name."""

import json
import os
import sys

import pytest
from server_helpers import Live
from test_goal_env import NARROW_GAP

from synthax.server.custom_maps import MAX_DOCUMENT

GOOD = json.dumps(NARROW_GAP)
NOT_THERE = "never-saved-0123abcd.json"

# file name -> bytes; none of these is a map
DAMAGED = {
    "empty": b"",
    "text": b"this is not json",
    "cut-short": GOOD[: len(GOOD) // 2].encode(),
    "bom": b"\xef\xbb\xbf" + GOOD.encode(),
    "binary": os.urandom(500),
    "a-list": b"[1, 2, 3]",
    "null": b"null",
    "a-number": b"42",
    "a-string": b'"narrow gap"',
    "nested-too-deep": b"[" * 90_000 + b"]" * 90_000,
    "too-big": b'{"name": "x", "pad": "' + b"x" * (MAX_DOCUMENT + 10) + b'"}',
}
# readable objects whose name is not the text a map's name should be
ODD_NAMES = {
    "name-number": {"name": 123},
    "name-list": {"name": ["a", "b"]},
    "name-object": {"name": {"x": 1}},
    "name-null": {"name": None},
    "name-no-name": {"size": [10, 10]},
    "name-very-long": {"name": "n" * 100_000},
}


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    root = tmp_path_factory.mktemp("corrupt_maps")
    maps = root / "maps"
    maps.mkdir()
    for name, data in DAMAGED.items():
        (maps / f"{name}.json").write_bytes(data)
    for name, doc in ODD_NAMES.items():
        (maps / f"{name}.json").write_text(json.dumps(doc))
    (maps / "a-folder.json").mkdir()
    (maps / "Not A Valid Name.json").write_text(GOOD)
    harmless = [sys.executable, "-c", "pass"]  # nothing here may start a real training
    server = Live(custom_dir=maps, runs_dir=root / "runs", allow_train=True, train_command=harmless, goal_train_command=harmless)
    server.good = server.call("POST", "/api/custom/saved", NARROW_GAP)[1]["file"]
    yield server
    server.close()


def test_the_list_answers_with_the_good_map_and_only_plain_entries(live):
    status, body = live.call("GET", "/api/custom/saved")
    assert status == 200
    files = [m["file"] for m in body["maps"]]
    assert live.good in files and len(files) == len(set(files))
    for entry in body["maps"]:
        assert set(entry) == {"file", "name"} and isinstance(entry["name"], str) and len(entry["name"]) <= 64, entry["file"]
    assert {m["file"]: m["name"] for m in body["maps"]}[live.good] == NARROW_GAP["name"]
    listed = {f[: -len(".json")] for f in files}
    assert not listed & (set(DAMAGED) | set(ODD_NAMES)), "a file that is not a valid map was listed"
    assert "a-folder" not in listed


@pytest.mark.parametrize("name", sorted(DAMAGED) + sorted(ODD_NAMES))
def test_opening_a_damaged_map_by_name_is_a_clean_refusal(live, name):
    status, body = live.call("GET", f"/api/custom/saved?file={name}.json")
    assert status == 400 and "damaged" in body["error"] and len(body["error"]) < 300, (status, body)


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_evaluating_or_training_on_a_damaged_map_is_a_refusal_not_a_crash(live, name):
    status, body = live.call("POST", "/api/eval", {"models": ["zero"], "map": f"{name}.json", "episodes": 1})
    assert 400 <= status < 500 and body["error"], (status, body)
    status, body = live.call("POST", "/api/train/start", {"map": f"{name}.json"})
    assert 400 <= status < 500 and body["error"], (status, body)


def test_the_good_map_still_opens_and_the_server_is_fine(live):
    status, body = live.call("GET", f"/api/custom/saved?file={live.good}")
    assert status == 200 and body["document"]["name"] == NARROW_GAP["name"]
    assert live.call("GET", f"/api/custom/saved?file={NOT_THERE}")[0] == 404
    assert live.call("GET", "/api/scenes")[0] == 200
