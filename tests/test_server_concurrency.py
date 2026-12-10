"""Several clients at once: no crash, and the session cap holds however the requests interleave."""

import threading

from server_helpers import Live

CLIENTS = 5
CAP = 2
SCENE = {"scene": "level"}


def run_clients(work):
    """Run ``work(index)`` on CLIENTS threads that start together; returns the exceptions they raised."""
    start = threading.Barrier(CLIENTS)
    errors = []

    def go(index):
        try:
            start.wait(10)
            work(index)
        except BaseException as e:  # a thread's failure must show up in the test, not vanish with it
            errors.append(e)

    threads = [threading.Thread(target=go, args=(i,)) for i in range(CLIENTS)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    assert not any(t.is_alive() for t in threads), "a client thread hung"
    return errors


def test_simultaneous_creates_never_pass_the_cap():
    live = Live(max_sessions=CAP, idle_timeout=1000.0)
    try:
        statuses = []
        errors = run_clients(lambda i: statuses.append(live.call("POST", "/api/sessions", SCENE)[0]))
        assert not errors, errors
        assert sorted(statuses) == [201] * CAP + [503] * (CLIENTS - CAP)
        assert len(live.server.sessions) == CAP
    finally:
        live.close()


def test_clients_creating_stepping_and_deleting_sessions():
    live = Live(max_sessions=CAP, idle_timeout=1000.0)
    seen = {"most": 0, "created": 0, "refused": 0}
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            seen["most"] = max(seen["most"], len(live.server.sessions))

    def work(index):
        for _ in range(4):
            status, view = live.call("POST", "/api/sessions", {**SCENE, "seed": index})
            assert status in (201, 503), (status, view)
            if status == 503:
                seen["refused"] += 1
                continue
            seen["created"] += 1
            sid = view["id"]
            for _ in range(3):
                status, _ = live.call("POST", f"/api/sessions/{sid}/control", {"cmd": "step", "n": 2})
                assert status == 200
            assert live.call("DELETE", f"/api/sessions/{sid}")[0] == 200
            assert live.call("GET", f"/api/sessions/{sid}")[0] == 404

    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        errors = run_clients(work)
    finally:
        stop.set()
        watcher.join(5)
    try:
        assert not errors, errors
        assert seen["created"] > 0 and seen["most"] <= CAP
        assert not live.server.sessions
    finally:
        live.close()
