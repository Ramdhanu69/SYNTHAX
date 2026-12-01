"""The optional training launcher: ``scripts/train_junction.py`` as a subprocess.

Off unless the server starts with ``--allow-train``. A request (``train_args``) is a JSON
object with ``run_name`` (letters, digits, ``_`` and ``-``, at most 64, not starting with
``-``) and optional
``total_timesteps`` (1000 to ``MAX_TIMESTEPS``, default 200000), ``seed`` (default 0),
``randomization`` (``off`` or ``on``) and ``traffic_levels`` (distinct levels 0 to 3,
default [0, 1, 2]). These become the script's own flags; nothing else reaches the command
line, and no shell is used. One run at a time, and none while an evaluation job runs.
The last ``LOG_LINES`` lines of its output are kept for ``view``.
"""

from __future__ import annotations

import re
import subprocess
import sys
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable

from .controls import MAX_SEED
from .evaljobs import JobError

MAX_TIMESTEPS = 5_000_000
LOG_LINES = 400
SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "train_junction.py"
_RUN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")  # never starts with "-", so never a flag


def train_args(body: Any) -> list[str]:
    if not isinstance(body, dict):
        raise JobError("body: expected a JSON object")
    unknown = sorted(set(body) - {"run_name", "total_timesteps", "seed", "randomization", "traffic_levels"})
    if unknown:
        raise JobError(f"{unknown[0]}: unknown key")
    name = body.get("run_name")
    if not isinstance(name, str) or not _RUN_NAME.fullmatch(name):
        raise JobError("run_name: expected 1 to 64 letters, digits, _ or -, starting with a letter or digit")
    out = ["--run-name", name]
    for key, lo, hi, default in (("total_timesteps", 1000, MAX_TIMESTEPS, 200_000), ("seed", 0, MAX_SEED, 0)):
        v = body.get(key, default)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise JobError(f"{key}: expected an integer {lo} to {hi}")
        out += ["--" + key.replace("_", "-"), str(v)]
    randomization = body.get("randomization", "off")
    if randomization not in ("off", "on"):
        raise JobError("randomization: expected off or on")
    levels = body.get("traffic_levels", [0, 1, 2])
    if (
        not isinstance(levels, list) or not 1 <= len(levels) <= 4 or len(set(levels)) != len(levels)
        or not all(not isinstance(v, bool) and v in (0, 1, 2, 3) for v in levels)
    ):
        raise JobError("traffic_levels: expected 1 to 4 distinct levels 0 to 3")
    return out + ["--randomization", randomization, "--traffic-levels", ",".join(str(v) for v in levels)]


class TrainLauncher:
    """``command`` is the program before the flags (default: this Python and the script)."""

    def __init__(self, command: list[str] | None = None) -> None:
        self.command = command or [sys.executable, str(SCRIPT)]
        self.proc: subprocess.Popen | None = None
        self.args: list[str] = []
        self.lines: deque[str] = deque(maxlen=LOG_LINES)
        self.lock = threading.Lock()

    def running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def start(self, body: Any, busy: Callable[[], bool]) -> dict[str, Any]:
        args = train_args(body)
        if self.command[-1] == str(SCRIPT) and not SCRIPT.is_file():
            raise JobError(f"training needs the repository's scripts folder ({SCRIPT} is missing)", 503)
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                raise JobError("busy: a training run is already running; stop it first", 409)
            if busy():
                raise JobError("busy: an evaluation job is running; wait or cancel it", 409)
            self.lines.clear()
            self.args = args
            self.proc = subprocess.Popen(
                self.command + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            proc = self.proc
        threading.Thread(target=self._read, args=(proc,), name="train-log", daemon=True).start()
        return self.view()

    def _read(self, proc: subprocess.Popen) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            self.lines.append(line.rstrip("\n"))
        proc.stdout.close()

    def stop(self) -> dict[str, Any]:
        with self.lock:
            proc = self.proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
        return self.view()

    def view(self) -> dict[str, Any]:
        with self.lock:
            proc = self.proc
        return {
            "running": proc is not None and proc.poll() is None,
            "returncode": None if proc is None else proc.poll(),
            "args": list(self.args),
            "lines": list(self.lines),
        }
