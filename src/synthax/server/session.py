"""``SimSession``: one live simulation (a ``SceneEnv`` or ``JunctionEnv``) and its driver.

A session is driven step by step (``step``) or in real time (``play``, then ``advance``
from a pacing loop). Real time is counted from the moment play started: ``advance``
runs the control steps due by the wall clock times ``speed``, so several callers never
double-step. What happens in an episode depends only on the seed, the level seed, the
driver and the number of steps, never on pacing.

``driver`` is a factory ``(env, seed) -> policy``; ``policy(observation)`` returns an
action. ``synthax.server.drivers`` has the named ones. A policy that raises ``ModelError``
(``synthax.models``) pauses the session and leaves the message in ``driver_error`` until
the next reset or driver change.

Every episode is recorded as a ``synthax.sim.trace`` trace (``trace``): one frame after the
reset and one after every step, so it is bounded by the episode length.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from synthax.models.adapter import ModelError
from synthax.scene.schema import Scene
from synthax.sim.trace import TraceRecorder

DriverFactory = Callable[[Any, int], Callable[[np.ndarray], np.ndarray]]
MIN_SPEED, MAX_SPEED = 0.1, 20.0
MAX_CATCH_UP = 120  # control steps run by one ``advance`` at most


@dataclass(frozen=True)
class JunctionSpec:
    """A generated junction: ``generate_junction(level_seed, traffic_level)``."""

    level_seed: int = 0
    traffic_level: int = 1
    drive_side: str = "left"
    extra_bots: tuple[str, ...] = ()  # one driver name per extra bot (``add_extra_bots``)


def zero_driver(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
    zero = np.zeros(env.action_space.shape, dtype=np.float32)
    return lambda observation: zero


def make_env(source: Scene | JunctionSpec) -> tuple[Any, int]:
    """The environment for a source and the level seed to reset it with. Extra junction bots
    without a free start slot raise ``ValueError`` here, before any environment exists."""
    if isinstance(source, JunctionSpec):
        from synthax.scene.scenarios import JunctionConfig, generate_junction
        from synthax.scene.scenarios.junction import add_extra_bots
        from synthax.sim.junction_env import JunctionEnv

        if source.extra_bots:
            junction = generate_junction(source.level_seed, source.traffic_level, JunctionConfig(drive_side=source.drive_side))
            add_extra_bots(junction, source.extra_bots)
        return JunctionEnv(source.traffic_level, drive_side=source.drive_side, extra_bots=source.extra_bots), source.level_seed
    if isinstance(source, Scene):
        from synthax.env import EnvConfig
        from synthax.sim.scene_env import FixedSceneSource, SceneEnv

        if source.ego.vehicle.type == "car":
            from synthax.sim.car_env import CarSceneEnv, junction_config

            return CarSceneEnv(FixedSceneSource(source), junction_config()), 0
        return SceneEnv(FixedSceneSource(source), EnvConfig()), 0
    raise TypeError(f"expected a Scene or a JunctionSpec, got {type(source).__name__}")


class SimSession:
    """A live simulation. Every public method holds the session lock."""

    def __init__(
        self,
        source: Scene | JunctionSpec,
        seed: int = 0,
        driver: DriverFactory = zero_driver,
        driver_name: str = "zero",
        bot_driver: Callable[[str], DriverFactory] | None = None,
    ) -> None:
        self.lock = threading.RLock()
        self.source = source
        self.seed = int(seed)
        self.driver = driver
        self.driver_name = driver_name
        self.bot_driver = bot_driver  # resolves the model drivers of extra junction bots
        self.speed = 1.0
        self.running = False
        self.closed = False
        self.env, self.level_seed = make_env(source)
        self.dt = 1.0 / self.env.config.control_hz
        self.last_access = time.monotonic()
        self._anchor(None)
        self.reset()

    # ----------------------------------------------------------- episode

    def reset(self, seed: int | None = None) -> None:
        with self.lock:
            if seed is not None:
                self.seed = int(seed)
            self.running = False
            self.observation, self.info = self.env.reset(seed=self.seed, options={"level_seed": self.level_seed})
            self.driver_error: str | None = None
            self.policy = self.driver(self.env, self.seed)
            self._attach_bot_models()
            self.action = np.zeros(self.env.action_space.shape, dtype=np.float32)
            self.reward = 0.0
            self.total_reward = 0.0
            self.steps = 0
            self.done = False
            self.min_clearance = self._clearance(float("inf"))
            self._on_reset()

    def _attach_bot_models(self) -> None:
        """Give each extra bot with a ``model:`` driver its policy (without ``bot_driver`` they wait).
        A policy with ``for_bot`` (a goal-only model) is given the bot, to observe from its seat."""
        if self.bot_driver is None:
            return
        for actor in self.env.actors:
            driver = getattr(actor, "driver", "")
            if driver.startswith("model:"):
                policy = self.bot_driver(driver)(self.env, self.seed)
                actor.policy = policy.for_bot(actor) if hasattr(policy, "for_bot") else policy

    def step(self, n: int = 1) -> int:
        """Run up to ``n`` control steps; stops at the end of the episode. Returns the steps run."""
        with self.lock:
            ran = 0
            while ran < n and not self.done:
                try:
                    self.action = np.asarray(self.policy(self.observation), dtype=np.float32)
                except ModelError as e:
                    self.driver_error = str(e)
                    self.running = False
                    break
                self.observation, reward, terminated, truncated, self.info = self.env.step(self.action)
                self.reward = float(reward)
                self.total_reward += self.reward
                self.steps += 1
                self.done = bool(terminated or truncated)
                self.min_clearance = self._clearance(self.min_clearance)
                ran += 1
                self._on_step()
            if self.done:
                self.running = False
            return ran

    def _clearance(self, smallest: float) -> float:
        """The environment's ``min_clearance`` when it reports one, else the running minimum
        of ``frames.current_clearance``."""
        if "min_clearance" in self.info:
            return float(self.info["min_clearance"])
        from .frames import current_clearance

        return min(smallest, current_clearance(self.env))

    def _on_reset(self) -> None:
        """Start the episode's trace."""
        self.trace = TraceRecorder(self.env.scene.name, self.dt)
        self.trace.record(self.env.world.snapshot(), self.info)

    def _on_step(self) -> None:
        self.trace.record(self.env.world.snapshot(), self.info)

    # ---------------------------------------------------------- real time

    def play(self, now: float | None = None) -> None:
        with self.lock:
            if not self.done:
                self.running = True
                self._anchor(now)

    def pause(self) -> None:
        with self.lock:
            self.running = False

    def set_speed(self, speed: float, now: float | None = None) -> None:
        with self.lock:
            if not MIN_SPEED <= float(speed) <= MAX_SPEED:
                raise ValueError(f"speed must be {MIN_SPEED} to {MAX_SPEED}, got {speed}")
            self.speed = float(speed)
            self._anchor(now)

    def _anchor(self, now: float | None) -> None:
        self._t0 = time.monotonic() if now is None else now
        self._steps_at_t0 = getattr(self, "steps", 0)

    def due(self, now: float | None = None) -> int:
        """Control steps the wall clock asks for now (0 when paused or done)."""
        with self.lock:
            if not self.running or self.done:
                return 0
            t = time.monotonic() if now is None else now
            target = int((t - self._t0) * self.speed / self.dt)
            return max(0, self._steps_at_t0 + target - self.steps)

    def advance(self, now: float | None = None) -> int:
        """Run the steps due now (at most ``MAX_CATCH_UP``; a slow host drops the rest)."""
        with self.lock:
            due = self.due(now)
            if due > MAX_CATCH_UP:
                due = MAX_CATCH_UP
                ran = self.step(due)
                self._anchor(now)  # fell behind: restart the clock instead of bursting
                return ran
            return self.step(due)

    # ------------------------------------------------------- configuration

    def set_driver(self, driver: DriverFactory, name: str) -> None:
        """Switch drivers now; the new one takes over from the current state."""
        with self.lock:
            self.policy = driver(self.env, self.seed)
            self.driver, self.driver_name = driver, name
            self.driver_error = None

    def set_source(self, source: Scene | JunctionSpec) -> None:
        """Load another scene or junction (a new environment) and reset."""
        with self.lock:
            env, level_seed = make_env(source)
            self.env.close()
            self.env, self.level_seed, self.source = env, level_seed, source
            self.dt = 1.0 / env.config.control_hz
            self.reset()

    def touch(self) -> None:
        self.last_access = time.monotonic()

    def close(self) -> None:
        with self.lock:
            if not self.closed:
                self.running = False
                self.closed = True
                self.env.close()
