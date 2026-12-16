"""The optional training launcher: ``scripts/train_junction.py``, ``scripts/train_goal.py`` or
``scripts/train_drone.py`` as a subprocess.

Off unless the server starts with ``--allow-train`` (the app turns it on unless ``--no-train``).

**Goal-only runs** (``start_goal``, request checked by ``goal_request``): a JSON object with
``map`` (the file name of a map saved in the server's ``custom_maps`` folder) or ``junction``
(true), and optional ``total_timesteps`` (``MIN_GOAL_TIMESTEPS`` to ``MAX_GOAL_TIMESTEPS``,
default 800000), ``n_envs`` (1 to ``MAX_ENVS``, default 4) and ``seed`` (default 0). The run
folder is ``<runs_dir>/app-<map slug or junction>-<YYYYmmdd-HHMMSS>``; ``--checkpoint-freq``
is fixed at ``GOAL_CHECKPOINT_FREQ`` so ``latest.npz`` stays fresh. ``request_stop`` writes the
run's STOP file, so it ends cleanly and exports its model.

**Drone runs** (``start_drone``, request checked by ``drone_request``): a JSON object with
optional ``total_timesteps`` (``MIN_GOAL_TIMESTEPS`` to ``MAX_GOAL_TIMESTEPS``, default
``DRONE_TIMESTEPS``) and ``seed`` (default 0). The run folder is
``<runs_dir>/app-drone-<YYYYmmdd-HHMMSS>``; the script exports the best model to
``<models_dir>/<run>.npz`` with its ``.json`` record when it ends. ``request_stop`` writes the
run's STOP file, as for a goal-only run.

**Junction runs** (``start``): a request (``train_args``) is a JSON
object with ``run_name`` (letters, digits, ``_`` and ``-``, at most 64, not starting with
``-``) and optional
``total_timesteps`` (1000 to ``MAX_TIMESTEPS``, default 200000), ``seed`` (default 0),
``randomization`` (``off`` or ``on``) and ``traffic_levels`` (distinct levels 0 to 3,
default [0, 1, 2]). These become the script's own flags; nothing else reaches the command
line, and no shell is used. One run of either kind at a time, and none while an evaluation
job runs. The last ``LOG_LINES`` lines of its output are kept for ``view``.
"""

from __future__ import annotations

import re
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

from .controls import MAX_SEED
from .custom_maps import FILE_NAME, CustomMaps, MapError
from .evaljobs import JobError

MAX_TIMESTEPS = 5_000_000
LOG_LINES = 400
SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "train_junction.py"
GOAL_SCRIPT = SCRIPT.with_name("train_goal.py")
DRONE_SCRIPT = SCRIPT.with_name("train_drone.py")
DRONE_TIMESTEPS = 900_000  # the app's Quick try: about 10 minutes at the measured 1,550 steps/s
MIN_GOAL_TIMESTEPS, MAX_GOAL_TIMESTEPS = 10_000, 20_000_000
MAX_ENVS = 8
GOAL_CHECKPOINT_FREQ = 100_000  # steps between latest.npz updates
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
        out += ["--" + key.replace("_", "-"), str(_int(body, key, lo, hi, default))]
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


def _int(body: dict, key: str, lo: int, hi: int, default: int) -> int:
    v = body.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise JobError(f"{key}: expected an integer {lo} to {hi}")
    return v


def goal_request(body: Any) -> dict[str, Any]:
    """A checked goal-only training request: ``map`` (a file name or None), ``total_timesteps``, ``n_envs``, ``seed``."""
    if not isinstance(body, dict):
        raise JobError("body: expected a JSON object")
    unknown = sorted(set(body) - {"map", "junction", "total_timesteps", "n_envs", "seed"})
    if unknown:
        raise JobError(f"{unknown[0]}: unknown key")
    if ("map" in body) == (body.get("junction") is True) or body.get("junction", True) is not True:
        raise JobError("map: give either map (a saved map's file name) or junction: true")
    if "map" in body and not (isinstance(body["map"], str) and FILE_NAME.fullmatch(body["map"])):
        raise JobError("map: expected a saved map's file name (<name>-<8 hex>.json)")
    return {
        "map": body.get("map"),
        "total_timesteps": _int(body, "total_timesteps", MIN_GOAL_TIMESTEPS, MAX_GOAL_TIMESTEPS, 800_000),
        "n_envs": _int(body, "n_envs", 1, MAX_ENVS, 4),
        "seed": _int(body, "seed", 0, MAX_SEED, 0),
    }


def drone_request(body: Any) -> dict[str, Any]:
    """A checked drone training request: ``total_timesteps`` and ``seed``."""
    if not isinstance(body, dict):
        raise JobError("body: expected a JSON object")
    unknown = sorted(set(body) - {"total_timesteps", "seed"})
    if unknown:
        raise JobError(f"{unknown[0]}: unknown key")
    return {
        "total_timesteps": _int(body, "total_timesteps", MIN_GOAL_TIMESTEPS, MAX_GOAL_TIMESTEPS, DRONE_TIMESTEPS),
        "seed": _int(body, "seed", 0, MAX_SEED, 0),
    }


def run_name(map_file: str | None, now: float | None = None, slug: str | None = None) -> str:
    """``app-<slug>-<YYYYmmdd-HHMMSS>``: the map file's name without its hash, ``junction``, or the given slug."""
    slug = slug if slug is not None else "junction" if map_file is None else re.sub(r"-[0-9a-f]{8}$", "", map_file[: -len(".json")])[:20].strip("-")
    return f"app-{slug or 'map'}-{time.strftime('%Y%m%d-%H%M%S', time.localtime(now))}"


class TrainLauncher:
    """``command``, ``goal_command`` and ``drone_command`` are the programs before the flags
    (default: this Python and the script). ``goal`` describes the current or last goal-only run,
    ``drone`` the current or last drone run (None before one)."""

    def __init__(self, command: list[str] | None = None, goal_command: list[str] | None = None,
                 drone_command: list[str] | None = None) -> None:
        self.command = command or [sys.executable, str(SCRIPT)]
        self.goal_command = goal_command or [sys.executable, str(GOAL_SCRIPT)]
        self.drone_command = drone_command or [sys.executable, str(DRONE_SCRIPT)]
        self.proc: subprocess.Popen | None = None
        self.reader: threading.Thread | None = None
        self.args: list[str] = []
        self.goal: dict[str, Any] | None = None
        self.drone: dict[str, Any] | None = None
        self.kind: str | None = None  # "junction" (train_junction.py), "goal" or "drone"
        self.stopping = False
        self.lines: deque[str] = deque(maxlen=LOG_LINES)
        self.lock = threading.Lock()

    def running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def start(self, body: Any, busy: Callable[[], bool]) -> dict[str, Any]:
        args = train_args(body)
        if self.command[-1] == str(SCRIPT) and not SCRIPT.is_file():
            raise JobError(f"training needs the repository's scripts folder ({SCRIPT} is missing)", 503)
        return self._launch(self.command, args, busy, "junction")

    def start_goal(self, body: Any, busy: Callable[[], bool], maps: CustomMaps, runs_dir: Path) -> dict[str, Any]:
        req = goal_request(body)
        if self.goal_command[-1] == str(GOAL_SCRIPT) and not GOAL_SCRIPT.is_file():
            raise JobError(f"training needs the repository's scripts folder ({GOAL_SCRIPT} is missing)", 503)
        document = None
        if req["map"] is not None:
            try:
                document = maps.read(req["map"])
            except MapError as e:
                raise JobError(f"map: {e}", e.status) from e
        now = time.time()
        name = run_name(req["map"], now)
        while (runs_dir / name).exists():  # a finished run may hold this name: take the next free second
            now += 1
            name = run_name(req["map"], now)
        run_dir = runs_dir / name
        where = ["--junction"] if document is None else ["--map", str(maps.folder / req["map"])]
        args = where + [
            "--out", str(run_dir), "--total-timesteps", str(req["total_timesteps"]), "--n-envs", str(req["n_envs"]),
            "--seed", str(req["seed"]), "--checkpoint-freq", str(GOAL_CHECKPOINT_FREQ),
        ]
        goal = {
            "run": name, "run_dir": run_dir, "kind": "junction" if document is None else "custom", "map": req["map"],
            "map_name": "junction" if document is None else str(document.get("name") or req["map"]),
            "document": document, "total_timesteps": req["total_timesteps"],
        }
        return self._launch(self.goal_command, args, busy, "goal", goal)

    def start_drone(self, body: Any, busy: Callable[[], bool], runs_dir: Path, models_dir: Path) -> dict[str, Any]:
        req = drone_request(body)
        if self.drone_command[-1] == str(DRONE_SCRIPT) and not DRONE_SCRIPT.is_file():
            raise JobError(f"training needs the repository's scripts folder ({DRONE_SCRIPT} is missing)", 503)
        now = time.time()
        while (runs_dir / (name := run_name(None, now, "drone"))).exists():
            now += 1
        run_dir = runs_dir / name
        args = ["--out", str(run_dir), "--total-timesteps", str(req["total_timesteps"]), "--seed", str(req["seed"]),
                "--models-dir", str(models_dir)]
        drone = {"run": name, "run_dir": run_dir, "models_dir": models_dir, "total_timesteps": req["total_timesteps"]}
        return self._launch(self.drone_command, args, busy, "drone", drone=drone)

    def _launch(self, command: list[str], args: list[str], busy: Callable[[], bool], kind: str,
                goal: dict[str, Any] | None = None, drone: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.lock:
            if self.proc is not None and self.proc.poll() is None:
                raise JobError("busy: a training run is already running; stop it first", 409)
            if busy():
                raise JobError("busy: an evaluation job is running; wait or cancel it", 409)
            self.lines.clear()
            self.args, self.kind, self.stopping = args, kind, False
            if goal is not None:
                self.goal = goal
            if drone is not None:
                self.drone = drone
            self.proc = subprocess.Popen(
                command + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
            )
            proc = self.proc
        self.reader = threading.Thread(target=self._read, args=(proc,), name="train-log", daemon=True)
        self.reader.start()
        return self.view()

    def _read(self, proc: subprocess.Popen) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            self.lines.append(line.rstrip("\n"))
        proc.stdout.close()

    def request_stop(self) -> dict[str, Any]:
        """A goal-only or drone run gets its STOP file (it ends cleanly, then exports); a junction run is stopped now."""
        with self.lock:
            goal_running = self.kind in ("goal", "drone") and self.proc is not None and self.proc.poll() is None
            run = self.goal if self.kind == "goal" else self.drone
            if goal_running and self.kind == "drone" and not run["run_dir"].is_dir():  # type: ignore[index]
                goal_running = False  # still starting up, nothing to save: end it now
            if goal_running:
                (run["run_dir"] / "STOP").write_text("")  # type: ignore[index]
                self.stopping = True
        return self.view() if goal_running else self.stop()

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
            if self.reader is not None:  # the process is gone, so its output ends and the reader with it
                self.reader.join(5)
        return self.view()

    def view(self) -> dict[str, Any]:
        with self.lock:
            proc, goal = self.proc, self.goal
        running = proc is not None and proc.poll() is None
        return {
            "running": running,
            "returncode": None if proc is None else proc.poll(),
            "kind": self.kind,
            "run": goal["run"] if goal and self.kind == "goal" else None,
            "map_name": goal["map_name"] if goal and self.kind == "goal" else None,
            "stopping": running and self.stopping,
            "args": list(self.args),
            "lines": list(self.lines),
        }
