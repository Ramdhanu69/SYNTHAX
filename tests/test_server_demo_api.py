"""GET /api/demo: the demo playlist over HTTP."""

import json

from server_helpers import Live

from synthax.server.demo import PLAYLIST_PATH, load_playlist


def test_serves_the_scenes_folder_playlist():
    live = Live(scenes_dir="scenes")
    try:
        status, body = live.call("GET", "/api/demo")
        assert status == 200 and body == load_playlist("scenes") and body["entries"]
        entry = body["entries"][0]
        # An entry is enough to start its session.
        req = {"scene": entry["scene"], "params": {"seed": entry["seed"], "traffic_level": entry["traffic_level"]}, "seed": entry["seed"], "driver": "oracle"}
        status, view = live.call("POST", "/api/sessions", req)
        assert status == 201 and view["frame"]["driver"] == "oracle"
        assert live.call("POST", "/api/demo", {})[0] == 405
    finally:
        live.close()


def test_no_playlist_is_empty_and_a_broken_one_is_a_server_error(tmp_path):
    live = Live(scenes_dir=tmp_path)
    try:
        status, body = live.call("GET", "/api/demo")
        assert status == 200 and body["entries"] == []
        (tmp_path / PLAYLIST_PATH).parent.mkdir()
        (tmp_path / PLAYLIST_PATH).write_text(json.dumps({"format": "nope"}), encoding="utf-8")
        status, body = live.call("GET", "/api/demo")
        assert status == 500 and "playlist" in body["error"]
    finally:
        live.close()
