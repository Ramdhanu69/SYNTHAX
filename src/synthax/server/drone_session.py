"""Drone sessions: a ``DroneEnv`` driven by the autopilot, random actions or a model, and its frames.

A session is created with scene id ``drone`` and ``params`` ``{"scene": "field_easy" | "field_dense" | "tunnel"}``
(default ``field_easy``). Its seed is also the scene's level seed, so a ``seed`` command flies a new layout.

Drivers: ``autopilot`` (``synthax.drone.autopilot``; it plans on the scene, which the observation never
holds), ``random``, ``zero`` and ``model:<id>``. A model whose sizes do not fit the drone's goal-only
observation (``DroneEnv``, 33 values, 4 actions) is refused with the registry's reason.

A drone frame: ``kind`` ``"drone"``, ``step``, ``time``, ``done``, ``running``, ``speed``, ``driver``,
``driver_status`` (plain words), ``driver_error``, ``seed``, ``scene``, ``arena`` (size), ``drone``
(``position``, ``attitude`` roll, pitch, yaw, ``velocity``, ``speed``, ``altitude``, ``action``), ``goal``
(``position``, ``radius``), ``boxes`` (``id``, ``kind``, ``center``, ``half``, ``z0``, ``z1``), ``path`` (the
autopilot's plan every ``PATH_STEP`` points, else empty) and ``hud``.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from synthax.drone.autopilot import Autopilot, box_distance
from synthax.drone.env import DroneEnv
from synthax.drone.scenes import SCENES, to_dict
from synthax.drone.world import ARENA, CONTROL_HZ, FLOOR
from synthax.models.adapter import ModelError
from synthax.sim.trace import TraceRecorder

from .drivers import MODEL_PREFIX, DriverError, model_driver, random_driver
from .session import DriverFactory, SimSession, zero_driver

DRONE_SCENE_ID = "drone"
DRIVERS = ("autopilot", "random", "zero")
PATH_STEP = 3  # resampled points (0.1 m apart) per frame point
_CRASH_WORDS = {FLOOR: "crashed into the floor", ARENA: "crashed into the arena wall"}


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


def drone_driver(name: Any, registry: Any) -> DriverFactory:
    """The factory for a drone driver name; ``DriverError`` for names a drone cannot use."""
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
                raise DriverError(f"model: unknown id {model_id[:80]!r}")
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
            super().reset()

    def _clearance(self, smallest: float) -> float:
        scene = self.env.scene
        lo = np.array([(b.center[0] - b.half[0], b.center[1] - b.half[1], b.z0) for b in scene.boxes]).reshape(-1, 3)
        hi = np.array([(b.center[0] + b.half[0], b.center[1] + b.half[1], b.z1) for b in scene.boxes]).reshape(-1, 3)
        now = float(box_distance(np.array([self.env.world.state().position]), lo, hi)[0])
        return min(smallest, now)

    def _snapshot(self) -> dict[str, tuple[float, float, float]]:
        s = self.env.world.state()
        return {"drone": (s.position[0], s.position[1], s.attitude[2])}

    def _on_reset(self) -> None:
        self.trace = TraceRecorder(f"drone {self.source.scene}", self.dt)
        self.trace.record(self._snapshot(), self.info)

    def _on_step(self) -> None:
        self.trace.record(self._snapshot(), self.info)

    def set_source(self, source: DroneSpec) -> None:
        with self.lock:
            env = DroneEnv(source.scene)
            self.env.close()
            self.env, self.source = env, source
            self.reset()


def drone_status(session: DroneSession) -> str:
    """Plain words: the end of the episode, else what the autopilot is doing (other drivers say nothing)."""
    info = session.info
    if session.driver_error:
        return f"model error: {session.driver_error}"
    if info.get("success"):
        return "arrived"
    if info.get("collided_with"):
        return _CRASH_WORDS.get(info["collided_with"], "crashed into an obstacle")
    if session.done:
        return "out of time"
    return getattr(session.policy, "status", "")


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
