"""``SceneEnv`` for a car ego among car traffic, and the junction scene source.

``CarSceneEnv`` changes only what a car needs: the action ``(steer, throttle)`` goes to
the car unchanged, the episode's domain parameters set the car's ``mass``,
``lateral_friction`` and ``speed_scale = wheel_radius / nominal``, car actors with a
``waypoints`` behaviour are ``TrafficCar`` bots, ``stationary`` car actors stay parked
(steer and throttle 0 keep the start speed of 0), extra junction bots
(``metadata["extra_bots"]``) are ``TrafficCar`` bots for the driver ``oracle`` and
``DrivenBot`` bots for any other driver, and ``info["min_clearance"]`` is the
smallest closest-points distance (m) from the ego to any active actor so far in the
episode, read once per control step. Observation, reward and termination are
``SceneEnv``'s; ``JunctionEnv`` (Stage 7B) replaces them.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pybullet as p

from synthax.env import EnvConfig
from synthax.randomization import DomainParams
from synthax.scene.scenarios import JunctionConfig, generate_junction
from synthax.scene.scenarios.junction import add_extra_bots
from synthax.scene.schema import ActorSpec

from .actors import Actor, make_actor
from .actors.traffic import TrafficCar
from .scene_env import SceneEnv
from .scene_world import EGO

CLEARANCE_RANGE = 6.0  # m: clearances beyond this are reported as this


class JunctionSource:
    """Scene source: the junction of ``level_seed`` at a traffic level.

    ``traffic_level`` is one level, or a tuple of levels cycled by the level seed;
    ``extra_bots`` adds one extra bot per driver name (``add_extra_bots``).
    """

    def __init__(
        self, traffic_level: int | tuple[int, ...] = 0, config: JunctionConfig | None = None, extra_bots: tuple[str, ...] = ()
    ) -> None:
        self.levels = (traffic_level,) if isinstance(traffic_level, int) else tuple(traffic_level)
        self.config = config or JunctionConfig()
        self.extra_bots = tuple(extra_bots)

    def level_of(self, level_seed: int) -> int:
        return self.levels[level_seed % len(self.levels)]

    def scene(self, level_seed: int):  # type: ignore[no-untyped-def]
        return add_extra_bots(generate_junction(level_seed, self.level_of(level_seed), self.config), self.extra_bots)


class CarSceneEnv(SceneEnv):
    """Drive a car ego to the scene's goal among car bots (see the module docstring)."""

    def __init__(self, scene_source: Any, config: EnvConfig | None = None) -> None:
        super().__init__(scene_source, config)
        if self._ego_type != "car":
            raise ValueError(f"CarSceneEnv drives a car ego, not {self._ego_type!r}")
        self._min_clearance = CLEARANCE_RANGE

    def reset(self, *, seed: int | None = None, options: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
        self._min_clearance = CLEARANCE_RANGE
        obs, info = super().reset(seed=seed, options=options)
        # SceneEnv built registry actors; car bots replace them. No actor draws from the stream.
        self.actors = [self._make_actor(spec) for spec in self.scene.actors]
        for actor, spec in zip(self.actors, self.scene.actors):
            actor.reset(spec, self._actor_rng)
        self._min_clearance = self.clearance()
        info["min_clearance"] = self._min_clearance
        return obs, info

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        obs, reward, terminated, truncated, info = super().step(action)
        self._min_clearance = min(self._min_clearance, self.clearance())
        info["min_clearance"] = self._min_clearance
        return obs, reward, terminated, truncated, info

    def clearance(self) -> float:
        """Closest-points distance (m) from the ego body to the nearest active actor body."""
        cid, ego = self.world.client_id, self.world.ego.body
        best = CLEARANCE_RANGE
        for vid, vehicle in self.world.vehicles.items():
            if vid == EGO or vid in self.world.despawned:
                continue
            for point in p.getClosestPoints(ego, vehicle.body, CLEARANCE_RANGE, physicsClientId=cid):
                best = min(best, point[8])
        return best

    def _make_actor(self, spec: ActorSpec) -> Actor:
        driver = self.scene.metadata.get("extra_bots", {}).get(spec.id)
        if driver is not None and driver != "oracle":
            from .junction_bots import DrivenBot  # imports junction_env, which imports this module

            return DrivenBot(self.config, driver, getattr(self, "perception", "lidar+tracks"))
        if spec.vehicle.type != "car" or spec.behavior.type == "stationary":
            return make_actor(spec, self.config)
        if spec.behavior.type != "waypoints":
            raise ValueError(f"actor {spec.id!r}: a car actor needs a 'waypoints' or 'stationary' behaviour")
        return TrafficCar(self.config)

    def _ego_overrides(self, params: DomainParams) -> dict[str, Any]:
        return {
            "mass": params.mass,
            "lateral_friction": params.lateral_friction,
            "speed_scale": params.wheel_radius / self.config.wheel_radius,
        }

    def _physical_command(self, command: np.ndarray) -> tuple[float, ...]:
        return float(command[0]), float(command[1])


def junction_config(**overrides: Any) -> EnvConfig:
    """``EnvConfig`` with the junction timeout of 40 s."""
    return EnvConfig(**{"max_episode_seconds": 40.0, **overrides})

