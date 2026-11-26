"""Gymnasium environment for scenes: an ego vehicle drives to the goal of a ``Scene``.

For a diffdrive ego it reproduces ``SynthaxEnv`` step for step (same observation,
reward, termination, actuator models, hidden effects and random streams), so a
scene made from a generated level gives the same episode as the frozen environment.
The vehicle-specific parts (spaces, command conversion, physics overrides,
observation, reward, termination, info) are small methods a subclass can override.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from synthax.actuators import Backlash, DelayLine
from synthax.engine import generate_level
from synthax.engine.world import MAX_DRIVE_FORCE
from synthax.env import EnvConfig
from synthax.randomization import DomainParams, ParamSampler, default_registry
from synthax.scene import Scene, load_scene, validate_scene
from synthax.scene.convert import level_to_scene
from synthax.sensors import corrupt_lidar

from .actors import Actor, WorldView, make_actor
from .scene_world import EGO, SceneWorld
from .vehicles import make_vehicle


class FixedSceneSource:
    """The same scene for every level seed."""

    def __init__(self, scene: Scene) -> None:
        validate_scene(scene)
        self._scene = scene

    def scene(self, level_seed: int) -> Scene:
        return self._scene


class LevelSceneSource:
    """The scene of ``generate_level(level_seed, arena_size, n_obstacles)``."""

    def __init__(self, arena_size: float = 10.0, n_obstacles: int = 6) -> None:
        self.arena_size = arena_size
        self.n_obstacles = n_obstacles

    def scene(self, level_seed: int) -> Scene:
        level = generate_level(level_seed, arena_size=self.arena_size, n_obstacles=self.n_obstacles)
        return level_to_scene(level)


def as_scene_source(scene_source: Any) -> Any:
    """A ``Scene`` or a path becomes a ``FixedSceneSource``; an object with a
    ``scene(level_seed)`` method is used as it is."""
    if isinstance(scene_source, Scene):
        return FixedSceneSource(scene_source)
    if isinstance(scene_source, (str, Path)):
        return FixedSceneSource(load_scene(scene_source))
    if callable(getattr(scene_source, "scene", None)):
        return scene_source
    raise TypeError("scene_source must be a Scene, a path, or an object with a scene(level_seed) method")


class SceneEnv(gym.Env):
    """Drive the scene's ego vehicle to its goal.

    ``config`` is the existing ``EnvConfig``: time, wheel kinematics, sensing, reward,
    randomization and hidden effects are used; ``arena_size``, ``n_obstacles`` and
    ``goal_radius`` are not (the scene gives bounds, obstacles and goal radius).

    For a diffdrive ego the action, observation, reward, episode end, ``info`` and the
    use of ``reset(seed=..., options={"level_seed": n, "params": ...})`` are those of
    ``SynthaxEnv``; the observation's goal distance is scaled by the bounds diagonal.
    Domain parameters ``mass`` and ``lateral_friction`` replace the ego's own.

    **Random streams**: as ``SynthaxEnv``, but the environment seed is split with
    ``SeedSequence(seed).spawn(3)``: children 0 and 1 are the parameter and hidden-effect
    streams (identical to ``SynthaxEnv``'s ``spawn(2)``), child 2 is the actor stream.
    The level seed picks the scene through ``scene_source.scene(level_seed)``.
    """

    metadata = {"render_modes": []}

    def __init__(self, scene_source: Any, config: EnvConfig | None = None) -> None:
        super().__init__()
        self.config = config or EnvConfig()
        self.source = as_scene_source(scene_source)
        c = self.config
        # The first scene fixes the ego type, and with it the spaces.
        ego_vehicle = self.source.scene(0).ego.vehicle
        self._ego_type = ego_vehicle.type
        self._action_dim = make_vehicle(ego_vehicle).action_dim
        self.world = SceneWorld(timestep=1.0 / c.physics_hz)
        self.scene: Scene | None = None
        self.action_space = spaces.Box(-1.0, 1.0, shape=(self._action_dim,), dtype=np.float32)
        self.observation_space = self._observation_space()

        self._steps = 0
        self._prev_distance = 0.0
        self._prev_action = np.zeros(self._action_dim, dtype=np.float32)
        self._level_seed = 0
        self._diagonal = 1.0
        self._param_rng: np.random.Generator | None = None
        self._sampler: ParamSampler | None = None
        self._noise_rng = np.random.default_rng(0)
        self._params: DomainParams | None = None
        self._param_rejections = 0
        self._delay = DelayLine(0, self._action_dim)
        self._backlash = Backlash(0.0, self._action_dim)
        self._hidden_rng: np.random.Generator | None = None
        self._actor_rng: np.random.Generator | None = None
        self.actors: list[Actor] = []
        self._actor_contacts: set[tuple[str, str]] = set()
        self._actor_collisions = 0
        self._wind_direction = (0.0, 0.0)
        self._gust_phase = 0.0

    # -------------------------------------------------------------- gym API

    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)
        if options and "level_seed" in options:
            self._level_seed = int(options["level_seed"])
        else:
            self._level_seed = int(self.np_random.integers(0, 2**31 - 1))
        c = self.config
        if seed is not None or self._sampler is None:
            param_seq, hidden_seq, actor_seq = np.random.SeedSequence(self.np_random_seed).spawn(3)
            self._param_rng = np.random.default_rng(param_seq)
            self._sampler = ParamSampler(default_registry(), self._param_rng)
            self._hidden_rng = np.random.default_rng(hidden_seq)
            self._actor_rng = np.random.default_rng(actor_seq)
        if c.hidden_effects is not None:
            angle = self._hidden_rng.uniform(0.0, 2.0 * math.pi)
            self._wind_direction = (math.cos(angle), math.sin(angle))
            self._gust_phase = self._hidden_rng.uniform(0.0, 2.0 * math.pi)
        r = c.randomization
        if r is not None:
            params, self._param_rejections = self._sampler.sample_valid(r.scale_k, r.max_redraws, r.probe)
        else:
            params = replace(self._sampler.nominal(), wheel_radius=c.wheel_radius)
            self._param_rejections = 0
        # Drawn every episode, so forcing parameters does not shift the stream.
        self._noise_rng = np.random.default_rng(int(self._param_rng.integers(0, 2**63 - 1)))
        if options and "params" in options:
            forced = options["params"]
            params = forced if isinstance(forced, DomainParams) else replace(params, **forced)
        self._params = params
        self._delay = DelayLine(params.command_delay_steps, self._action_dim)
        self._backlash = Backlash(params.backlash, self._action_dim)

        scene = self.source.scene(self._level_seed)
        if scene.ego.vehicle.type != self._ego_type:
            raise ValueError(
                f"scene {scene.name!r} has a {scene.ego.vehicle.type!r} ego; this environment drives {self._ego_type!r}"
            )
        self.scene = scene
        (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
        self._diagonal = math.hypot(x1 - x0, y1 - y0)
        self.world.load(scene, **self._ego_overrides(params))
        self.actors = [make_actor(spec, c) for spec in scene.actors]
        for actor, spec in zip(self.actors, scene.actors):
            actor.reset(spec, self._actor_rng)
        self._actor_contacts = set()
        self._actor_collisions = 0
        self._steps = 0
        self._prev_action = np.zeros(self._action_dim, dtype=np.float32)
        self._prev_distance = self._goal_distance()
        return self._observation(), self._info(success=False, collided_with=None)

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        c = self.config
        action = np.clip(np.asarray(action, dtype=np.float32), -1.0, 1.0)
        command = self._backlash(self._delay(action))
        h = c.hidden_effects
        if h is not None:
            command = command + self._hidden_rng.normal(0.0, h.vibration_std, len(command))
        physical = self._physical_command(command)
        actor_commands = self._actor_commands()

        collided_with = None
        for i in range(c.substeps):
            self.world.actuate(EGO, physical)
            for aid, actor_command in actor_commands.items():
                self.world.actuate(aid, actor_command)
            if h is not None:
                t = (self._steps * c.substeps + i) / c.physics_hz
                gust = 1.0 + h.gust_amplitude * math.sin(2.0 * math.pi * t / h.gust_period + self._gust_phase)
                force = h.wind_fraction * MAX_DRIVE_FORCE * gust
                self.world.push(EGO, force * self._wind_direction[0], force * self._wind_direction[1])
            self.world.step()
            collided_with = self._collided()
            if collided_with is not None:
                break
        collided = collided_with is not None
        self._count_actor_collisions()

        self._steps += 1
        distance = self._goal_distance()
        success = distance < self.scene.ego.goal.radius and not collided
        reward = self._reward(distance, success, collided)
        self._prev_distance = distance
        self._prev_action = action

        terminated, truncated = self._episode_end(success, collided)
        return self._observation(), reward, terminated, truncated, self._info(success, collided_with)

    def close(self) -> None:
        self.world.close()

    # --------------------------------------------------------------- actors

    def _actor_commands(self) -> dict[str, tuple[float, ...]]:
        """One command per active actor for this control step; despawns actors that ask for it."""
        view = WorldView(self.world, self._steps / self.config.control_hz)
        commands = {}
        for actor in self.actors:
            if actor.id in self.world.despawned:
                continue
            command = actor.act(view)
            if actor.despawned:
                self.world.despawn(actor.id)
                view = WorldView(self.world, view.time)  # the despawned body moved: drop cached reads
            else:
                commands[actor.id] = command
        return commands

    def _count_actor_collisions(self) -> None:
        """Count new actor contacts with static bodies or other actors (the ego's end the episode)."""
        pairs: set[tuple[str, str]] = set()
        for actor in self.actors:
            if actor.id in self.world.despawned:
                continue
            static, vehicles = self.world.contacts(actor.id)
            pairs.update((actor.id, s) for s in static)
            pairs.update(tuple(sorted((actor.id, v))) for v in vehicles if v != EGO)  # type: ignore[misc]
        self._actor_collisions += len(pairs - self._actor_contacts)
        self._actor_contacts = pairs

    # ------------------------------------------- vehicle-specific (override)

    def _observation_space(self) -> spaces.Box:
        n = self.config.lidar_beams
        low = np.concatenate([np.zeros(n + 1), -np.ones(6)]).astype(np.float32)
        high = np.ones(n + 7, dtype=np.float32)
        return spaces.Box(low, high, dtype=np.float32)

    def _ego_overrides(self, params: DomainParams) -> dict[str, Any]:
        """Ego vehicle parameters taken from the episode's domain parameters."""
        return {"mass": params.mass, "lateral_friction": params.lateral_friction}

    def _physical_command(self, command: np.ndarray) -> tuple[float, ...]:
        """Normalized wheel commands to forward speed and yaw rate, with the real wheel radius."""
        c = self.config
        left, right = (float(a) * c.max_wheel_speed for a in command)
        radius = self._params.wheel_radius  # the real radius, which the policy cannot know
        speed = radius * (left + right) / 2.0
        yaw_rate = radius * (right - left) / c.track_width
        return speed, yaw_rate

    def _collided(self) -> str | None:
        """What the ego touches: ``"wall"`` for any static body, else an actor id, else None."""
        static, vehicles = self.world.contacts(EGO)
        if static:
            return "wall"
        return vehicles[0] if vehicles else None

    def _reward(self, distance: float, success: bool, collided: bool) -> float:
        c = self.config
        return (
            c.progress_weight * (self._prev_distance - distance)
            - c.time_penalty
            - (c.collision_penalty if collided else 0.0)
            + (c.goal_bonus if success else 0.0)
        )

    def _episode_end(self, success: bool, collided: bool) -> tuple[bool, bool]:
        terminated = success or collided
        truncated = not terminated and self._steps >= self.config.max_steps
        return terminated, truncated

    def _goal_distance(self) -> float:
        pose = self.world.pose(EGO)
        gx, gy = self.scene.ego.goal.position
        return math.hypot(gx - pose.x, gy - pose.y)

    def _observation(self) -> np.ndarray:
        c = self.config
        pose = self.world.pose(EGO)
        gx, gy = self.scene.ego.goal.position
        bearing = math.atan2(gy - pose.y, gx - pose.x) - pose.yaw
        speed, yaw_rate = self.world.velocity(EGO)
        p = self._params
        lidar = self.world.raycast(EGO, c.lidar_beams, c.lidar_range)[0]
        lidar = corrupt_lidar(lidar, c.lidar_range, p.lidar_noise_std, p.lidar_dropout, self._noise_rng)
        lidar = lidar / c.lidar_range
        obs = np.concatenate(
            [
                lidar,
                [self._goal_distance() / self._diagonal],
                [math.sin(bearing), math.cos(bearing)],
                [speed / c.max_speed, yaw_rate / c.max_yaw_rate],
                self._prev_action,
            ]
        )
        return np.clip(obs, self.observation_space.low, self.observation_space.high).astype(np.float32)

    def _info(self, success: bool, collided_with: str | None) -> dict[str, Any]:
        return {
            "level_seed": self._level_seed,
            "success": success,
            "collided": collided_with is not None,
            "collided_with": collided_with,
            "actor_collisions": self._actor_collisions,
            "distance_to_goal": self._goal_distance(),
            "episode_steps": self._steps,
            "domain_params": self._params.to_dict(),
            "param_rejections": self._param_rejections,
        }
