"""Named drivers for sessions: ``zero``, ``random``, ``oracle``, ``path`` and ``policy:<path.zip>``.

``make_driver(name)`` returns a factory ``(env, seed) -> policy`` for ``SimSession``.

- ``zero``: the zero action (wheels or throttle and steering at rest).
- ``random``: uniform actions in [-1, 1] from ``default_rng(seed)``.
- ``oracle``: ``JunctionOracle`` for a car ego (the scene needs an ``ego_route`` path),
  ``SceneOracle`` otherwise.
- ``path``: ``EgoPathFollower`` for a car ego on the scene's ``ego_route`` path; it stops
  for what its own rays see on the route.
- ``policy:<path.zip>``: a Stable-Baselines3 PPO model, loaded lazily (torch is imported
  only here). Observation statistics are applied when a VecNormalize file sits next to
  the model under the training script's name (``model.zip`` and ``vecnormalize.pkl``,
  ``best_model.zip`` and ``best_vecnormalize.pkl``, ``model_N_steps.zip`` and
  ``model_vecnormalize_N_steps.pkl``) or as ``<stem>_vecnormalize.pkl``. Actions are
  deterministic. Model files are pickles: load only your own.
- ``model:<id>``: a model of the server's ``synthax.models`` registry (built-ins,
  ``.npz`` files, the ``--policy-file``); the server resolves the id (``model_driver``).
- ``model:run:<run>``: the newest ``latest.npz`` of a training run, loaded again at every reset
  (``follow_run_driver``), so a viewer sees the bot get better; its status names the checkpoint.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .session import DriverFactory, zero_driver

NAMES = ("zero", "random", "oracle", "path")
POLICY_PREFIX = "policy:"
MODEL_PREFIX = "model:"


class DriverError(ValueError):
    """A driver name that cannot be used."""


def random_driver(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
    rng = np.random.default_rng(seed)
    shape = env.action_space.shape
    return lambda observation: rng.uniform(-1.0, 1.0, size=shape).astype(np.float32)


def oracle_driver(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
    base = env.unwrapped
    if base._ego_type == "car":
        if not any(path.id == "ego_route" for path in base.scene.paths):
            raise DriverError("oracle: a car ego needs a path with id 'ego_route' to follow")
        from synthax.sim.junction_oracle import JunctionOracle

        return JunctionOracle(base)
    from synthax.sim.oracle import SceneOracle

    return SceneOracle(base)


def path_driver(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
    from synthax.sim.path_follower import EgoPathFollower

    try:
        return EgoPathFollower(env)
    except ValueError as e:
        raise DriverError(str(e)) from e


def driver_status(policy: Any, info: dict[str, Any]) -> str:
    """A short text of what the driver is doing; empty for drivers that do not say.

    For ``JunctionOracle``: ``approaching``, ``stopped at the line, yielding to cross
    traffic``, ``going``, ``clearing the junction`` (any part of the car in the conflict
    zone) and ``arrived`` (the goal is reached). For ``EgoPathFollower``: its ``status``,
    or ``arrived`` once the goal is reached."""
    from synthax.sim.junction_oracle import JunctionOracle
    from synthax.sim.path_follower import EgoPathFollower
    from synthax.sim.vehicles.car import HALF_EXTENTS

    if isinstance(policy, Followed):
        return policy.status
    if isinstance(policy, EgoPathFollower):
        return "arrived" if info.get("success") else policy.status
    policy = getattr(policy, "oracle", policy)  # the built-in oracle model wraps one
    if not isinstance(policy, JunctionOracle):
        return ""
    if info.get("success"):
        return "arrived"
    if policy.phase == "approach":
        return "approaching"
    if policy.phase == "wait":
        return "stopped at the line, yielding to cross traffic"
    enter, leave = policy.span
    if policy.progress + HALF_EXTENTS[0] >= enter and policy.progress - HALF_EXTENTS[0] <= leave:
        return "clearing the junction"
    return "going"


def vecnormalize_path(model: Path) -> Path | None:
    """The VecNormalize statistics saved with a model, or None."""
    stem = model.stem
    names = [f"{stem}_vecnormalize.pkl"]
    if stem == "model":
        names.append("vecnormalize.pkl")
    elif stem.endswith("_model"):
        names.append(stem[: -len("model")] + "vecnormalize.pkl")
    m = re.fullmatch(r"(.*)_(\d+)_steps", stem)
    if m:
        names.append(f"{m.group(1)}_vecnormalize_{m.group(2)}_steps.pkl")
    for name in names:
        if (model.parent / name).is_file():
            return model.parent / name
    return None


def policy_driver(path: str | Path) -> DriverFactory:
    model_path = Path(path)
    if model_path.suffix != ".zip":
        raise DriverError(f"policy: expected a .zip model file, got {str(path)!r}")
    if not model_path.is_file():
        raise DriverError(f"policy: no model file at {str(path)!r}")
    try:
        from stable_baselines3 import PPO
        from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize
    except ImportError as e:
        raise DriverError(f"policy drivers need torch and stable-baselines3 (pip install -e .[train]); {e}") from e
    model = PPO.load(str(model_path), device="cpu")
    stats = vecnormalize_path(model_path)

    def factory(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
        if model.observation_space.shape != env.observation_space.shape:
            raise DriverError(
                f"policy: the model observes {model.observation_space.shape}, this scene gives {env.observation_space.shape}"
            )
        norm = None
        if stats is not None:
            norm = VecNormalize.load(str(stats), DummyVecEnv([lambda: env]))
            norm.training = False

        def act(observation: np.ndarray) -> np.ndarray:
            obs = observation if norm is None else norm.normalize_obs(observation)
            action, _ = model.predict(obs, deterministic=True)
            return np.asarray(action, dtype=np.float32)

        return act

    return factory


def model_driver(factory: Callable[[Any, int], Any]) -> DriverFactory:
    """A driver from a ``synthax.models`` factory: the adapter, reset for the episode. A model
    that does not fit the environment raises ``DriverError``."""
    from synthax.models.adapter import ModelError

    def make(env: Any, seed: int) -> Callable[[np.ndarray], np.ndarray]:
        try:
            adapter = factory(env, seed)
            adapter.reset()
        except ModelError as e:
            raise DriverError(str(e)) from e
        return adapter

    return make


class Followed:
    """The model a followed run gave at one reset: calls and attributes go to its adapter (a goal
    model keeps ``for_bot``); ``status`` says which checkpoint it is."""

    def __init__(self, adapter: Any, steps: int | None) -> None:
        self.adapter = adapter
        self.status = "newest model of the run" if steps is None else f"model after {steps:,} steps"

    def __call__(self, observation: np.ndarray) -> np.ndarray:
        return self.adapter(observation)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.adapter, name)


def follow_run_driver(models: Any, run: str) -> DriverFactory:
    """``model:run:<run>``: at every reset the run's newest ``latest.npz`` (``ModelRegistry.latest``) is
    loaded. The run is checked now, so a bad run id or a run without a model fails before any session."""
    models.latest(run)

    def make(env: Any, seed: int) -> Followed:
        from synthax.models.adapter import ModelError

        try:
            factory, steps = models.latest(run)
            adapter = factory(env, seed)
            adapter.reset()
        except ModelError as e:
            raise DriverError(str(e)) from e
        return Followed(adapter, steps)

    return make


def make_driver(name: str) -> DriverFactory:
    """The driver factory for a name; raises ``DriverError`` for an unknown or unusable one."""
    if not isinstance(name, str):
        raise DriverError(f"driver: expected a string, got {type(name).__name__}")
    if name == "zero":
        return zero_driver
    if name == "random":
        return random_driver
    if name == "oracle":
        return oracle_driver
    if name == "path":
        return path_driver
    if name.startswith(POLICY_PREFIX):
        return policy_driver(name[len(POLICY_PREFIX) :])
    raise DriverError(f"driver: unknown {name!r}; expected one of {', '.join(NAMES)} or policy:<path.zip>")
