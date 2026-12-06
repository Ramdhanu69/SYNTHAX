"""Built-in models: ``oracle`` (``JunctionOracle``), ``random``, ``zero`` (do nothing) and ``path``.

``BUILTINS[name](env, seed)`` makes the adapter for an environment. They fit any action
space; the oracle and the path follower (``EgoPathFollower``, the expert of custom maps) read
privileged state and need a car ego with an ``ego_route`` path (``PROBLEMS[name](env)`` says
why not, or None). Make them after the environment's first reset.
"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from .adapter import ModelAdapter, ModelError


def oracle_problem(env: Any) -> str | None:
    base = env.unwrapped
    if getattr(base, "_ego_type", None) != "car" or not any(p.id == "ego_route" for p in base.scene.paths):
        return "oracle: needs a car ego with an 'ego_route' path (the junction)"
    return None


def path_problem(env: Any) -> str | None:
    base = env.unwrapped
    if getattr(base, "_ego_type", None) != "car" or not any(p.id == "ego_route" for p in base.scene.paths):
        return "path: needs a car ego with a route (draw one in the map editor)"
    return None


class OracleModel(ModelAdapter):
    metadata = {"name": "oracle", "description": "The scripted junction driver (privileged state).", "source": "builtin"}

    def __init__(self, env: Any, seed: int) -> None:
        problem = oracle_problem(env)
        if problem:
            raise ModelError(problem)
        from synthax.sim.junction_oracle import JunctionOracle

        self.env = env.unwrapped
        self.action_dim = int(env.action_space.shape[0])
        self.oracle = JunctionOracle(self.env)

    def reset(self) -> None:
        from synthax.sim.junction_oracle import JunctionOracle

        self.oracle = JunctionOracle(self.env)

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.oracle(obs)


class RandomModel(ModelAdapter):
    """Uniform actions in the action bounds; the same sequence in every episode of a seed."""

    metadata = {"name": "random", "description": "Uniform random actions, seeded by the episode seed.", "source": "builtin"}

    def __init__(self, env: Any, seed: int) -> None:
        self.seed = seed
        self.low, self.high = env.action_space.low, env.action_space.high
        self.action_dim = int(env.action_space.shape[0])
        self.reset()

    def reset(self) -> None:
        self.rng = np.random.default_rng(self.seed)

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.rng.uniform(self.low, self.high).astype(np.float32)


class ZeroModel(ModelAdapter):
    metadata = {"name": "zero", "description": "Do nothing: the zero action every step.", "source": "builtin"}

    def __init__(self, env: Any, seed: int) -> None:
        self.action_dim = int(env.action_space.shape[0])

    def act(self, obs: np.ndarray) -> np.ndarray:
        return np.zeros(self.action_dim, dtype=np.float32)


class PathModel(ModelAdapter):
    """The path follower on the scene's route; made again at every reset, since jittered scenes move the route."""

    metadata = {
        "name": "path", "description": "The path follower: follows the map's route, stops for what its rays see.",
        "source": "builtin",
    }

    def __init__(self, env: Any, seed: int) -> None:
        problem = path_problem(env)
        if problem:
            raise ModelError(problem)
        self.env = env.unwrapped
        self.action_dim = int(env.action_space.shape[0])
        self.reset()

    def reset(self) -> None:
        from synthax.sim.path_follower import EgoPathFollower

        self.follower = EgoPathFollower(self.env)

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.follower(obs)


BUILTINS: dict[str, Callable[[Any, int], ModelAdapter]] = {
    "oracle": OracleModel, "random": RandomModel, "zero": ZeroModel, "path": PathModel,
}
PROBLEMS: dict[str, Callable[[Any], str | None]] = {"oracle": oracle_problem, "path": path_problem}
