"""``GET /api/sessions/<id>/stream``: paced server-sent events."""

import http.client
import json
import threading
import time

import pytest
from server_helpers import Live


@pytest.fixture
def live():
    server = Live(scenes_dir="scenes")
    yield server
    server.close()


class Stream:
    def __init__(self, live, sid):
        self.conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
        self.conn.request("GET", f"/api/sessions/{sid}/stream")
        self.resp = self.conn.getresponse()

    def event(self):
        """The next event as (name, data); comments are skipped."""
        name, data = None, None
        while True:
            line = self.resp.fp.readline().decode("utf-8")
            if line == "":
                return None
            line = line.rstrip("\n")
            if line == "":
                if name is not None:
                    return name, data
                continue
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])

    def close(self):
        self.resp.close()  # the response holds the socket open until closed too
        self.conn.close()


def _session(live, **body):
    return live.call("POST", "/api/sessions", {"scene": "file:two_rooms", **body})[1]["id"]


def test_stream_is_paced_at_control_rate_times_speed(live):
    sid = _session(live, driver="random")
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "speed", "value": 2.0})
    s = Stream(live, sid)
    assert s.resp.status == 200 and s.resp.getheader("Content-Type").startswith("text/event-stream")
    name, first = s.event()
    assert name == "frame" and first["step"] == 0 and not first["running"]
    t0 = time.monotonic()
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "play"})
    steps = []
    while time.monotonic() - t0 < 1.0:
        name, frame = s.event()
        steps.append(frame["step"])
    elapsed = time.monotonic() - t0
    assert steps == sorted(steps)
    assert steps[-1] <= elapsed * 30 * 2.0 + 2  # never faster than the clock
    assert steps[-1] >= 0.3 * 30 * 2.0  # and not stalled
    s.close()


def test_paused_stream_sends_changes_only(live):
    sid = _session(live)
    s = Stream(live, sid)
    assert s.event()[1]["step"] == 0
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 5})
    assert s.event()[1]["step"] == 5
    s.close()


def test_delete_ends_the_stream(live):
    sid = _session(live)
    s = Stream(live, sid)
    s.event()
    live.call("DELETE", f"/api/sessions/{sid}")
    assert s.event() == ("end", {})
    s.close()


def test_client_disconnect_is_clean(live):
    sid = _session(live, driver="random")
    live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "play"})
    before = threading.active_count()
    s = Stream(live, sid)
    s.event()
    s.close()
    deadline = time.monotonic() + 5.0
    while threading.active_count() > before and time.monotonic() < deadline:
        time.sleep(0.05)
    assert threading.active_count() <= before  # the handler thread ended
    assert live.call("GET", f"/api/sessions/{sid}/frame")[0] == 200
    assert live.call("DELETE", f"/api/sessions/{sid}")[0] == 200


def test_streaming_keeps_a_session_alive_and_idle_ones_are_reaped(live):
    watched, idle = _session(live), _session(live)
    s = Stream(live, watched)
    s.event()
    live.server.idle_timeout = 0.5
    time.sleep(1.2)  # the stream pings and touches its session meanwhile
    assert live.call("GET", "/api/scenes")[0] == 200  # any request reaps
    assert watched in live.server.sessions and idle not in live.server.sessions
    s.close()
