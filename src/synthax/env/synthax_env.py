"""Gymnasium environment: a differential-drive robot navigating a generated arena."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from ..actuators import Backlash, DelayLine, HiddenEffects
from ..engine import World, generate_level
from ..engine.world import MAX_DRIVE_FORCE, RobotParams
from ..randomization import DomainParams, ParamSampler, RandomizationConfig, default_registry
from ..sensors import corrupt_lidar


@dataclass(frozen=True)
class EnvConfig:
    """All environment settings. Defaults give a 1.0 m/s top speed."""

    # Time
    physics_hz: int = 240
    control_hz: int = 30
    max_episode_seconds: float = 30.0
    # Differential drive
    wheel_radius: float = 0.05  # m
    track_width: float = 0.3  # m
    max_wheel_speed: float = 20.0  # rad/s
    # Level
    arena_size: float = 10.0  # m
    n_obstacles: int = 6
    # Sensing
    lidar_beams: int = 16
    lidar_range: float = 6.0  # m
    # Termination
    goal_radius: float = 0.4  # m
    # Reward weights
    progress_weight: float = 1.0  # per metre of reduction in goal distance
    time_penalty: float = 0.01  # per control step
    collision_penalty: float = 10.0
    goal_bonus: float = 10.0
    # Domain randomization; None = off, every episode uses the nominal parameters
    randomization: RandomizationConfig | None = None
    # HRP wind and motor vibration (not in the registry); None = off
    hidden_effects: HiddenEffects | None = None

    def __post_init__(self) -> None:
        if self.physics_hz % self.control_hz != 0:
            raise ValueError("physics_hz must be a whole multiple of control_hz")

    @property
    def substeps(self) -> int:
        return self.physics_hz // self.control_hz

    @property
    def max_steps(self) -> int:
        return round(self.max_episode_seconds * self.control_hz)

    @property
    def max_speed(self) -> float:
        """Forward speed with both wheels at full speed, m/s."""
        return self.wheel_radius * self.max_wheel_speed

    @property
    def max_yaw_rate(self) -> float:
        """Yaw rate with wheels at full speed in opposite directions, rad/s."""
        return 2.0 * self.wheel_radius * self.max_wheel_speed / self.track_width


class SynthaxEnv(gym.Env):
    """Navigate from the left edge of a generated arena to a goal on the right edge.

    **Action** ``Box(-1, 1, (2,))``: normalized left and right wheel speeds,
    converted with differential-drive kinematics (see ``EnvConfig``).

    **Observation** flat float32 vector of ``lidar_beams + 7`` values:

    ====================== ======================================================
    ``[0 : lidar_beams]``  LiDAR distance / ``lidar_range``, in [0, 1]
    ``[lidar_beams]``      distance to goal / arena diagonal, in [0, 1]
    ``[+1], [+2]``         sin, cos of the goal bearing in the robot frame
    ``[+3]``               forward speed / max speed, clipped to [-1, 1]
    ``[+4]``               yaw rate / max yaw rate, clipped to [-1, 1]
    ``[+5], [+6]``         previous action (left, right)
    ====================== ======================================================

    **Reward** per step: ``progress_weight * (previous - current goal distance)
    - time_penalty - collision_penalty (on collision) + goal_bonus (on goal)``.

    **Episode end**: ``terminated`` on reaching the goal or on touching any wall;
    ``truncated`` at ``max_episode_seconds``. ``info`` holds ``level_seed``,
    ``success``, ``collided``, ``distance_to_goal``, ``episode_steps``,
    ``domain_params`` (dict) and ``param_rejections`` (count).

    ``reset(options={"level_seed": n})`` picks the level; otherwise the level
    seed is drawn from the environment's own seeded generator.

    **Domain randomization**: with ``EnvConfig.randomization`` set, ``reset`` draws
    a ``DomainParams`` per episode, redrawing any set the validity guard rejects
    (counted in ``info["param_rejections"]``); ``reset(options={"params": DomainParams | dict})``
    forces one (a dict overrides the nominal values it names; forced values are not
    checked). The issued action passes through the command delay and backlash, then
    the real wheel radius converts it to speed; the action mapping and the
    observation scaling keep the nominal ``EnvConfig`` constants. The previous action
    in the observation is the one the agent issued. LiDAR noise and dropout change
    only the observation, never the state used for reward, termination or ``info``.

    **Random streams** (see ``docs/seeds.md``): the level stream is ``self.np_random``
    and makes the same calls with randomization on or off. Parameters come from a
    separate generator spawned from the environment seed, and each episode's
    sensor noise from a generator seeded by a draw from the parameter stream.

    **Hidden effects** (``EnvConfig.hidden_effects``, off by default): a wind force on
    the robot body and noise on the wheel commands after backlash, drawn from a fourth
    generator spawned from the environment seed. When off, nothing is drawn from it.
    """

    metadata = {"render_modes": []}

    def __init__(self, config: EnvConfig | None = None) -> None:
        super().__init__()
        self.config = config or EnvConfig()
        c = self.config
        self.world = World(timestep=1.0 / c.physics_hz)
        self.level = None
        self._diagonal = c.arena_size * math.sqrt(2.0)

        n = c.lidar_beams
        self.action_space = spaces.Box(-1.0, 1.0, shape=(2,), dtype=np.float32)
        low = np.concatenate([np.zeros(n + 1), -np.ones(6)]).astype(np.float32)
        high = np.ones(n + 7, dtype=np.float32)
        self.observation_space = spaces.Box(low, high, dtype=np.float32)

        self._steps = 0
        self._prev_distance = 0.0
        self._prev_action = np.zeros(2, dtype=np.float32)
        self._level_seed = 0
        self._param_rng: np.random.Generator | None = None
        self._sampler: ParamSampler | None = None
        self._noise_rng = np.random.default_rng(0)
        self._params: DomainParams | None = None
        self._param_rejections = 0
        self._delay = DelayLine(0)
        self._backlash = Backlash(0.0)
        self._hidden_rng: np.random.Generator | None = None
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
        # Seeded here, after the level draw, so the level stream is untouched.
        if seed is not None or self._sampler is None:
            param_seq, hidden_seq = np.random.SeedSequence(self.np_random_seed).spawn(2)
            self._param_rng = np.random.default_rng(param_seq)
            self._sampler = ParamSampler(default_registry(), self._param_rng)
            self._hidden_rng = np.random.default_rng(hidden_seq)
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
        self._delay = DelayLine(params.command_delay_steps)
        self._backlash = Backlash(params.backlash)

        self.level = generate_level(self._level_seed, arena_size=c.arena_size, n_obstacles=c.n_obstacles)
        self.world.load(self.level, RobotParams(mass=params.mass, lateral_friction=params.lateral_friction))
        self._steps = 0
        self._prev_action = np.zeros(2, dtype=np.float32)
        self._prev_distance = self._goal_distance()
        return self._observation(), self._info(success=False, collided=False)

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        c = self.config
        action = np.clip(np.asarray(action, dtype=np.float32), -1.0, 1.0)
        command = self._backlash(self._delay(action))
        h = c.hidden_effects
        if h is not None:
            command = command + self._hidden_rng.normal(0.0, h.vibration_std, 2)
        left, right = (float(a) * c.max_wheel_speed for a in command)
        radius = self._params.wheel_radius  # the real radius, which the policy cannot know
        speed = radius * (left + right) / 2.0
        yaw_rate = radius * (right - left) / c.track_width

        collided = False
        for i in range(c.substeps):
            self._actuate(speed, yaw_rate)
            if h is not None:
                t = (self._steps * c.substeps + i) / c.physics_hz
                gust = 1.0 + h.gust_amplitude * math.sin(2.0 * math.pi * t / h.gust_period + self._gust_phase)
                force = h.wind_fraction * MAX_DRIVE_FORCE * gust
                self.world.push(force * self._wind_direction[0], force * self._wind_direction[1])
            self.world.step()
            if self.world.touching_walls():
                collided = True
                break

        self._steps += 1
        distance = self._goal_distance()
        success = distance < c.goal_radius and not collided
        reward = (
            c.progress_weight * (self._prev_distance - distance)
            - c.time_penalty
            - (c.collision_penalty if collided else 0.0)
            + (c.goal_bonus if success else 0.0)
        )
        self._prev_distance = distance
        self._prev_action = action

        terminated = success or collided
        truncated = not terminated and self._steps >= c.max_steps
        return self._observation(), reward, terminated, truncated, self._info(success, collided)

    def close(self) -> None:
        self.world.close()

    # ------------------------------------------------------------- internals

    def _actuate(self, speed: float, yaw_rate: float) -> None:
        """Send one velocity command to the robot; called once per physics step.

        Single point where commands reach the physics. Uses the force-based
        ``World.drive_force``, so mass and friction affect motion.
        """
        self.world.drive_force(speed, yaw_rate)

    def _goal_distance(self) -> float:
        pose = self.world.robot_pose()
        gx, gy = self.level.goal
        return math.hypot(gx - pose.x, gy - pose.y)

    def _observation(self) -> np.ndarray:
        c = self.config
        pose = self.world.robot_pose()
        gx, gy = self.level.goal
        bearing = math.atan2(gy - pose.y, gx - pose.x) - pose.yaw
        speed, yaw_rate = self.world.robot_velocity()
        p = self._params
        lidar = self.world.raycast(c.lidar_beams, c.lidar_range)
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

    def _info(self, success: bool, collided: bool) -> dict[str, Any]:
        return {
            "level_seed": self._level_seed,
            "success": success,
            "collided": collided,
            "distance_to_goal": self._goal_distance(),
            "episode_steps": self._steps,
            "domain_params": self._params.to_dict(),
            "param_rejections": self._param_rejections,
        }
