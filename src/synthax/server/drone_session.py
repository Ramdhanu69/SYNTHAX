"""Drone sessions: a ``DroneEnv`` driven by the autopilot, random actions or a model, and its frames.

A session is created with scene id ``drone`` and ``params`` ``{"scene": "field_easy" | "field_dense" | "tunnel"}``
(default ``field_easy``). Its seed is also the scene's level seed, so a ``seed`` command flies a new layout.

Drivers: ``autopilot`` (``synthax.drone.autopilot``; it plans on the scene, which the observation never
holds), ``random``, ``zero`` and ``model:<id>``. A model whose sizes do not fit the drone's goal-only
observation (``DroneEnv``, 33 values, 4 actions) is refused with the registry's reason.

``model:run:<run>`` watches a training run: every reset loads the run's newest ``latest.npz`` and builds the
world of the phase the run is in now (its ``progress.jsonl``); ``model:run:<run>/NN_label`` flies one of its
milestones in that milestone's phase. A file that carries ``action_std`` (a run still training, and its
milestones) flies with that exploration noise, as the learner practises; a finished run's model does not. Before the first ``latest.npz`` the session flies nothing and takes the
checkpoint as soon as it appears.

A drone frame: ``kind`` ``"drone"``, ``step``, ``time``, ``done``, ``running``, ``speed``, ``driver``,
``driver_status`` (plain words), ``driver_error``, ``waiting`` (no checkpoint yet), ``stage`` (the phase of a
watched run's world, else None), ``seed``, ``scene``, ``arena`` (size), ``drone``
(``position``, ``attitude`` roll, pitch, yaw, ``velocity``, ``speed``, ``altitude``, ``action``), ``goal``
(``position``, ``radius``), ``boxes`` (``id``, ``kind``, ``center``, ``half``, ``z0``, ``z1``), ``path`` (the
autopilot's plan every ``PATH_STEP`` points, else empty) and ``hud``.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from synthax.drone.autopilot import Autopilot
from synthax.drone.env import DroneEnv
from synthax.drone.scenes import SCENES, to_dict
from synthax.drone.stages import DroneGoalSource
from synthax.drone.world import ARENA, CONTROL_HZ, FLOOR
from synthax.models.adapter import ModelError, UnknownModelError
from synthax.sim.trace import TraceRecorder
from synthax.train.curriculum import STAGES
from synthax.train.progress import read_lines

from .drivers import MODEL_PREFIX, DriverError, model_driver, random_driver
from .session import DriverFactory, SimSession, zero_driver

DRONE_SCENE_ID = "drone"
DRIVERS = ("autopilot", "random", "zero")
PATH_STEP = 3  # resampled points (0.1 m apart) per frame point
ON_FLOOR_STEPS = 30  # control steps (1 s) still resting on the floor before the status says so
_CRASH_WORDS = {FLOOR: "crashed into the floor", ARENA: "crashed into the arena wall"}
RUN_DRIVER = MODEL_PREFIX + "run:"
WAITING = "Learning from nothing: waiting for its first checkpoint"
LOOK_EVERY = 0.5  # s between looks for a watched run's first checkpoint
_MILESTONE = re.compile(r"[0-9]{2}_(untrained|final|stage_([a-z0-9]{1,8}))")
_STAGES = {s["name"]: s for s in STAGES["drone"]}


class DroneParamsError(ValueError):
    """Bad drone scene parameters."""


@dataclass(frozen=True)
class DroneSpec:
    scene: str = "field_easy"


def drone_spec(params: Any) -> DroneSpec:
    if not isinstance(params, dict):
        raise DroneParamsError("params: expected an object")
    unknown = sorted(set(params) - {"scene"})
    if unknown:
        raise DroneParamsError(f"{unknown[0]}: unknown parameter for drone")
    scene = params.get("scene", DroneSpec.scene)
    if scene not in SCENES:
        raise DroneParamsError(f"scene: expected one of {', '.join(SCENES)}, got {scene!r}")
    return DroneSpec(scene)


class AutopilotDriver:
    """The autopilot as a session policy: it reads the drone's state from the environment's world."""

    def __init__(self, env: DroneEnv) -> None:
        self.env = env
        self.pilot = Autopilot(env.scene)

    @property
    def status(self) -> str:
        return self.pilot.status

    def __call__(self, observation: np.ndarray) -> np.ndarray:
        return self.pilot.act(self.env.world.state()).astype(np.float32)


def autopilot_driver(env: Any, seed: int) -> AutopilotDriver:
    if not isinstance(env.unwrapped, DroneEnv):
        raise DriverError("autopilot: flies drones only")
    return AutopilotDriver(env.unwrapped)


class Waiting:
    """The pilot of a watched run that has no checkpoint yet; the session does not step it."""

    status = WAITING

    def __call__(self, observation: np.ndarray) -> np.ndarray:
        raise ModelError(WAITING)


class Practising:
    """A watched run's model flying as the learner does in training: its mean action plus the exploration
    noise saved with it, seeded by the attempt. Early on, the mean action alone never leaves the floor."""

    def __init__(self, adapter: Any, seed: int) -> None:
        self.adapter = adapter
        self.low, self.high = adapter.manifest["action_low"], adapter.manifest["action_high"]
        self.std = adapter.manifest["action_std"]
        self.rng = np.random.default_rng(seed)

    def __call__(self, observation: np.ndarray) -> np.ndarray:
        noisy = self.adapter(observation) + self.rng.normal(0.0, self.std)
        return np.clip(noisy, self.low, self.high).astype(np.float32)


class FollowRun:
    """The driver factory of ``model:run:<run>`` (the newest model) and ``model:run:<run>/NN_label`` (a
    milestone). Only ``.npz`` files found in the run's listings are read. ``pending`` is the run the server
    has just started, whose folder may not exist yet."""

    def __init__(self, registry: Any, run: str, label: str = "", pending: str | None = None) -> None:
        if label and not _MILESTONE.fullmatch(label):
            raise UnknownModelError(f"model: unknown milestone {label[:40]!r}")
        if not (registry.has_run(run) or (pending and run == pending)):
            raise UnknownModelError(f"There is no training run called {run[:40]!r}.")
        self.registry, self.run, self.label = registry, run, label
        self.model_id = f"run:{run}/{label or 'latest'}"
        if label:
            registry.factory(self.model_id)  # a milestone must be there now
        self._next_look = 0.0

    def stage(self) -> dict[str, Any]:
        """The curriculum stage whose world the next reset builds."""
        m = _MILESTONE.fullmatch(self.label)
        if m and m.group(1) == "untrained":
            name = "a"
        elif m and m.group(2):
            name = m.group(2)
        else:
            path = self.registry.run_file(self.run, "progress.jsonl")
            rows = read_lines(path) if path else []
            name = rows[-1].get("stage") if rows else "a"
        return dict(_STAGES.get(name, _STAGES["a"]))

    def ready(self) -> bool:
        """Whether the first checkpoint is there now; looks at most every ``LOOK_EVERY`` seconds."""
        if time.monotonic() < self._next_look:
            return False
        self._next_look = time.monotonic() + LOOK_EVERY
        return self.registry.run_file(self.run, "latest.npz") is not None

    def __call__(self, env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
        try:
            model = self.registry.factory(self.model_id)(env, seed)
            return Practising(model, seed) if "action_std" in getattr(model, "manifest", {}) else model
        except UnknownModelError:
            return Waiting()
        except (ModelError, OSError) as e:  # a model that does not fit or cannot be read: the session says so
            message = str(e)

            def broken(observation: np.ndarray) -> np.ndarray:
                raise ModelError(message)

            return broken


def drone_driver(name: Any, registry: Any, pending: str | None = None) -> DriverFactory:
    """The factory for a drone driver name; ``DriverError`` for names a drone cannot use."""
    if isinstance(name, str) and name.startswith(RUN_DRIVER):
        run, _, label = name[len(RUN_DRIVER) :].partition("/")
        try:
            return FollowRun(registry, run, label, pending)
        except ModelError as e:
            raise DriverError(str(e)) from e
    if name == "autopilot":
        return autopilot_driver
    if name == "random":
        return random_driver
    if name == "zero":
        return zero_driver
    if isinstance(name, str) and name.startswith(MODEL_PREFIX):
        model_id = name[len(MODEL_PREFIX) :]

        def make(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
            entry = next((e for e in registry.entries(env) if e["id"] == model_id), None)
            if entry is None:
                raise UnknownModelError(f"model: unknown id {model_id[:80]!r}")
            if "error" in entry or not entry["compatible"]:
                raise DriverError(entry.get("error") or entry["reason"])
            try:
                factory = registry.factory(model_id)
            except ModelError as e:
                raise DriverError(str(e)) from e
            return model_driver(factory)(env, seed)

        return make
    raise DriverError(f"driver: a drone is flown by {', '.join(DRIVERS)} or model:<id>, not {str(name)[:80]!r}")


class DroneSession(SimSession):
    """A ``SimSession`` over a ``DroneEnv``; the session seed is also the level seed."""

    kind = "drone"

    def __init__(
        self, source: DroneSpec, seed: int = 0, driver: DriverFactory = zero_driver, driver_name: str = "zero", **_: Any
    ) -> None:
        self.lock = threading.RLock()
        self.source = source
        self.seed = int(seed)
        self.driver = driver
        self.driver_name = driver_name
        self.bot_driver = None
        self.speed = 1.0
        self.running = False
        self.closed = False
        self.env = DroneEnv(source.scene)
        self._named = self.env.source
        self.level_seed = self.seed
        self.dt = 1.0 / CONTROL_HZ
        self.last_access = time.monotonic()
        self._anchor(None)
        self.reset()

    def reset(self, seed: int | None = None) -> None:
        with self.lock:
            if seed is not None:
                self.seed = int(seed)
            self.level_seed = self.seed
            stage = getattr(self.driver, "stage", None)  # a watched run flies in its phase's world
            self.env.source = self._named if stage is None else DroneGoalSource(stage())
            super().reset()

    def step(self, n: int = 1) -> int:
        with self.lock:
            return 0 if isinstance(self.policy, Waiting) else super().step(n)

    def advance(self, now: float | None = None) -> int:
        with self.lock:
            if not (self.running and isinstance(self.policy, Waiting)):
                return super().advance(now)
            self._anchor(now)  # nothing flies, and no steps pile up, while it waits
            if self.driver.ready():
                self.reset()
                self.play(now)
            return 0

    def _on_reset(self) -> None:
        self.trace = TraceRecorder(f"drone {self.source.scene}", self.dt)
        self.trace.record(self.env.world.snapshot(), self.info)

    def _on_step(self) -> None:
        self.trace.record(self.env.world.snapshot(), self.info)

    def set_source(self, source: DroneSpec) -> None:
        with self.lock:
            env = DroneEnv(source.scene)
            self.env.close()
            self.env, self.source, self._named = env, source, env.source
            self.reset()


def drone_status(session: DroneSession) -> str:
    """Plain words: the end of the episode, else what the autopilot is doing, else that the drone has not taken off."""
    info = session.info
    if session.driver_error:
        return f"model error: {session.driver_error}"
    if info.get("success"):
        return "arrived"
    if info.get("collided_with"):
        return _CRASH_WORDS.get(info["collided_with"], "crashed into an obstacle")
    airborne = session.env.world.airborne
    if session.done:
        return "out of time" if airborne else "out of time without leaving the floor"
    status = getattr(session.policy, "status", "")
    if not status and not airborne and session.steps >= ON_FLOOR_STEPS:
        return "sitting on the floor: it has not taken off"
    return status


def drone_frame(session: DroneSession) -> dict[str, Any]:
    """The frame of a drone session now. Reads the world; changes nothing."""
    from .frames import num

    def nums(values: Any) -> list[float | None]:
        return [num(v) for v in values]

    with session.lock:
        env, info = session.env, session.info
        scene, s = env.scene, env.world.state()
        pilot = getattr(session.policy, "pilot", None)
        path = [] if pilot is None or len(pilot.path) == 0 else np.vstack([pilot.path[::PATH_STEP], pilot.path[-1:]])
        t = session.steps * session.dt
        speed = float(np.linalg.norm(s.velocity))
        plain = to_dict(scene)
        return {
            "kind": "drone",
            "step": session.steps,
            "time": num(t),
            "done": session.done,
            "running": session.running,
            "speed": num(session.speed),
            "driver": session.driver_name,
            "driver_status": drone_status(session),
            "driver_error": session.driver_error,
            "waiting": isinstance(session.policy, Waiting),
            "stage": info.get("stage"),
            "seed": session.seed,
            "scene": session.source.scene,
            "arena": plain["size"],
            "drone": {
                "position": nums(s.position),
                "attitude": nums(s.attitude),
                "velocity": nums(s.velocity),
                "speed": num(speed),
                "altitude": num(s.position[2]),
                "action": nums(session.action),
            },
            "goal": {"position": plain["goal"], "radius": plain["goal_radius"]},
            "boxes": plain["boxes"],
            "path": [nums(p) for p in path],
            "hud": {
                "speed": num(speed),
                "altitude": num(s.position[2]),
                "goal_distance": num(info["distance_to_goal"]),
                "time": num(t),
                "collided_with": info.get("collided_with"),
                "clearance": num(session._clearance(float("inf"))),
                "min_clearance": num(session.min_clearance),
                "reward": num(session.reward),
                "return": num(session.total_reward),
                "success": bool(info.get("success", False)),
                "steps": session.steps,
                "level_seed": session.level_seed,
            },
        }
