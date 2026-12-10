"""Closing the server while a training run or an evaluation job is going leaves nothing behind.

A training run and an evaluation job never run together (each start is refused with 409 while the
other is going), so each is closed on in turn. ``Live.close`` is what the app does when its window
closes: shutdown, then server_close.
"""

import sys
import threading
import time

from server_helpers import Live

START = {"junction": True}
FAKE = """import time
print("training", flush=True)
for i in range(600):
    print("step", i, flush=True)
    time.sleep(0.05)
"""


def our_threads():
    return [t.name for t in threading.enumerate() if t.name.startswith(("eval-", "train-log"))]


def wait_for(predicate, what, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def test_closing_during_training_stops_the_process_and_its_reader(tmp_path):
    fake = tmp_path / "fake_train.py"
    fake.write_text(FAKE)
    live = Live(models_dir=tmp_path / "models", allow_train=True, goal_train_command=[sys.executable, str(fake)],
                custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    try:
        assert live.call("POST", "/api/train/start", START)[0] == 202
        wait_for(lambda: live.call("GET", "/api/train/log")[1]["lines"], "the first training line")
        proc = live.server.training.proc
        status, body = live.call("POST", "/api/eval", {"models": ["zero"], "episodes": 1})
        assert status == 409 and "training" in body["error"]
    finally:
        live.close()
    assert proc.poll() is not None
    assert our_threads() == []


def test_closing_during_an_evaluation_job_cancels_it_and_ends_its_thread(tmp_path):
    live = Live(models_dir=tmp_path / "models", allow_train=True, custom_dir=tmp_path / "maps", runs_dir=tmp_path / "runs")
    try:
        status, job = live.call("POST", "/api/eval", {"models": ["oracle", "random"], "episodes": 200, "traffic_level": 0})
        assert status == 202
        assert live.call("POST", "/api/train/start", START)[0] == 409
        wait_for(lambda: live.call("GET", f"/api/eval/{job['id']}")[1]["progress"]["done"] > 0, "the first episode")
    finally:
        live.close()
    assert live.server.evaljobs.get(job["id"]).status == "cancelled"
    assert our_threads() == []
