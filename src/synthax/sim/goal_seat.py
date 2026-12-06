"""Drive a car with a goal-only model (``Synthax-Goal-v0``) inside any car environment.

A goal-only model takes ``GoalEnv``'s observation (LiDAR, goal bearing and distance, its own
motion, its previous action, with or without the nearest actors). ``GoalDriver`` builds that
observation inside another car environment (a ``CarSceneEnv`` of a custom map, a
``JunctionEnv``) by running ``GoalEnv._observation`` on a small stand-in for a ``GoalEnv``,
so the layout is ``GoalEnv``'s own code; the observation the environment hands the driver is
not used. ``GoalEnv`` itself is not changed.

``for_bot(bot)`` gives the same model for an extra junction bot (``DrivenBot``): it observes
from the bot's seat without sensor noise, and the end of the bot's route is its goal.
"""

from __future__ import annotations

import copy
import math
from types import SimpleNamespace
from typing import Any

import numpy as np

from synthax.models.adapter import ModelAdapter, ModelError
from synthax.models.numpy_mlp import NumpyMLP

from .actors.base import WorldView
from .goal_env import GoalEnv
from .junction_bots import _tracks as seat_tracks
from .junction_env import N_TRACKS

GOAL_ENV_ID = "Synthax-Goal-v0"
NOISELESS = SimpleNamespace(lidar_noise_std=0.0, lidar_dropout=0.0)


def goal_dims(lidar_beams: int) -> tuple[int, int]:
    """Observation sizes of a goal-only model: without and with the nearest-actor block."""
    return lidar_beams + 8, lidar_beams + 8 + 4 * N_TRACKS


def goal_problem(manifest: dict[str, Any], env: Any) -> str | None:
    """Why a goal-only model cannot drive this environment's ego, or None."""
    base = env.unwrapped
    name = f"model {manifest['name']!r} ({GOAL_ENV_ID})"
    if getattr(base, "_ego_type", None) != "car":
        return f"{name} drives cars only"
    dims = goal_dims(base.config.lidar_beams)
    if manifest["obs_dim"] not in dims or manifest["action_dim"] != 2:
        return (f"{name} does not fit: it observes {manifest['obs_dim']} values and outputs {manifest['action_dim']} "
                f"actions; a goal-only car observes {dims[0]} or {dims[1]} and outputs 2")
    return None


class _EgoSeat:
    """What ``GoalEnv._observation`` reads, taken from another car environment's ego."""

    _tracks = GoalEnv._tracks

    def __init__(self, env: Any, tracks: bool, noise_rng: np.random.Generator) -> None:
        self._env = env
        self.tracks = tracks
        self._noise_rng = noise_rng  # its own stream, so the environment's noise draws are not disturbed

    def __getattr__(self, name: str) -> Any:
        return getattr(self._env, name)


class _SeatWorld:
    """The ego-side world calls of ``GoalEnv._observation``, answered for vehicle ``vid``."""

    def __init__(self, view: WorldView, vid: str) -> None:
        self._view, self._vid = view, vid
        self.ego = SimpleNamespace(steering=view.steering(vid))

    def pose(self, _: str) -> Any:
        return self._view.pose(self._vid)

    def velocity(self, _: str) -> tuple[float, float]:
        return self._view.velocity(self._vid)

    def raycast(self, _: str, beams: int, max_range: float) -> tuple[np.ndarray, np.ndarray]:
        return self._view.raycast(self._vid, beams, max_range)


class _BotSeat:
    """What ``GoalEnv._observation`` reads, from the seat of vehicle ``vid`` heading for ``goal``."""

    _params = NOISELESS

    def __init__(self, env: Any, vid: str, goal: tuple[float, float], prev_action: np.ndarray, tracks: bool) -> None:
        self._view, self._vid, self._goal = WorldView(env.world, 0.0), vid, goal
        self.config = env.config
        self.tracks = tracks
        self.world = _SeatWorld(self._view, vid)
        self.scene = SimpleNamespace(ego=SimpleNamespace(goal=SimpleNamespace(position=goal)))
        self._prev_action = prev_action
        self._noise_rng = None  # no noise: nothing is drawn

    def _goal_distance(self) -> float:
        pose = self._view.pose(self._vid)
        return math.hypot(self._goal[0] - pose.x, self._goal[1] - pose.y)

    def _tracks(self) -> np.ndarray:
        return seat_tracks(self._view, self._vid)


class GoalDriver(ModelAdapter):
    """A goal-only ``NumpyMLP`` driving the ego of ``env`` (or, after ``for_bot``, an extra bot)."""

    action_dim = 2

    def __init__(self, model: NumpyMLP, env: Any, seed: int) -> None:
        problem = goal_problem(model.manifest, env)
        if problem:
            raise ModelError(problem)
        self.model, self.env, self.seed = model, env.unwrapped, seed
        self.metadata = model.metadata
        self.tracks = model.manifest["obs_dim"] == goal_dims(self.env.config.lidar_beams)[1]
        self.bot: Any = None
        self.reset()

    def reset(self) -> None:
        self.model.reset()
        self.noise_rng = np.random.default_rng(self.seed)

    def for_bot(self, bot: Any) -> GoalDriver:
        out = copy.copy(self)
        out.bot = bot
        return out

    def observation(self) -> np.ndarray:
        if self.bot is None:
            return GoalEnv._observation(_EgoSeat(self.env, self.tracks, self.noise_rng))
        goal = tuple(self.bot.spec.behavior.points[-1])
        return GoalEnv._observation(_BotSeat(self.env, self.bot.id, goal, self.bot.prev_action, self.tracks))

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.model.act(self.observation())
