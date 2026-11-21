"""Headless PyBullet world: static geometry, one planar robot, and raycasts.

Scope of this version:
- The robot is a single rigid box commanded by forward speed and yaw rate,
  either kinematically (``drive``, ignores mass and friction) or through forces
  (``drive_force``). Wheels are not modelled as bodies; actuator delay arrives
  in Phase 3.
- The ground is frictionless. In force mode the tyre forces of
  ``drive_force`` stand in for ground friction.
- Rays are cast from the robot centre outward and report distance from that
  centre, clipped to ``max_range``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from types import TracebackType

import numpy as np
import pybullet as p

from .geometry import Box, Pose2D
from .levels import Level

WALL_HEIGHT = 0.5
ROBOT_HALF_EXTENTS = (0.2, 0.15, 0.05)  # length, width, height (half-extents)
ROBOT_MASS = 1.0
ROBOT_FRICTION = 0.8
_RAY_CLEARANCE = 0.01
# Force-mode drive. The gains are fixed, so the controller does not know the mass.
MAX_DRIVE_FORCE = 10.0  # N, both motors together
SPEED_GAIN = 10.0  # N per m/s of forward-speed error
YAW_GAIN = 0.5  # N m per rad/s of yaw-rate error
HALF_TRACK = ROBOT_HALF_EXTENTS[1]  # m, wheel to centre line


@dataclass(frozen=True)
class RobotParams:
    """Physical properties of the robot; Phase 3 randomizes these."""

    mass: float = ROBOT_MASS  # kg
    lateral_friction: float = ROBOT_FRICTION  # tyre grip coefficient; also robot-wall contacts

    def __post_init__(self) -> None:
        if self.mass <= 0.0:
            raise ValueError("mass must be positive")
        if self.lateral_friction < 0.0:
            raise ValueError("lateral_friction must be non-negative")


class World:
    """One PyBullet physics client in DIRECT (headless) mode.

    Each instance owns its own client, so several worlds can run side by side.
    Use it as a context manager, or call ``close()`` when done.
    """

    def __init__(self, timestep: float = 1.0 / 240.0, gravity: float = -9.81) -> None:
        if timestep <= 0.0:
            raise ValueError("timestep must be positive")
        self.timestep = timestep
        self.gravity = gravity
        self._cid: int | None = p.connect(p.DIRECT)
        self._wall_ids: set[int] = set()
        self._robot_id: int | None = None
        self._level: Level | None = None
        self._robot_params = RobotParams()
        self._reset_scene()

    # ------------------------------------------------------------------ setup

    @property
    def client_id(self) -> int:
        if self._cid is None:
            raise RuntimeError("World is closed")
        return self._cid

    def _reset_scene(self) -> None:
        cid = self.client_id
        p.resetSimulation(physicsClientId=cid)
        p.setGravity(0.0, 0.0, self.gravity, physicsClientId=cid)
        p.setTimeStep(self.timestep, physicsClientId=cid)
        ground = p.createCollisionShape(p.GEOM_PLANE, physicsClientId=cid)
        ground_id = p.createMultiBody(0.0, ground, physicsClientId=cid)
        p.changeDynamics(ground_id, -1, lateralFriction=0.0, physicsClientId=cid)
        self._wall_ids = set()
        self._robot_id = None

    def load(self, level: Level, robot: RobotParams = RobotParams()) -> None:
        """Replace the current scene with ``level`` and place the robot at its start."""
        self._reset_scene()
        self._level = level
        self._robot_params = robot
        for box in level.walls:
            self._add_static_box(box)
        self._spawn_robot(level.start)

    def reset(self) -> None:
        """Rebuild the currently loaded level and robot, returning the robot to its start."""
        if self._level is None:
            raise RuntimeError("no level loaded; call load() first")
        self.load(self._level, self._robot_params)

    def _add_static_box(self, box: Box) -> None:
        cid = self.client_id
        shape = p.createCollisionShape(
            p.GEOM_BOX,
            halfExtents=[box.hx, box.hy, WALL_HEIGHT / 2.0],
            physicsClientId=cid,
        )
        body = p.createMultiBody(
            0.0,
            shape,
            basePosition=[box.cx, box.cy, WALL_HEIGHT / 2.0],
            physicsClientId=cid,
        )
        self._wall_ids.add(body)

    def _spawn_robot(self, pose: Pose2D) -> None:
        cid = self.client_id
        hx, hy, hz = ROBOT_HALF_EXTENTS
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, hz], physicsClientId=cid)
        orientation = p.getQuaternionFromEuler([0.0, 0.0, pose.yaw])
        body = p.createMultiBody(
            baseMass=self._robot_params.mass,
            baseCollisionShapeIndex=shape,
            basePosition=[pose.x, pose.y, hz],
            baseOrientation=orientation,
            physicsClientId=cid,
        )
        p.changeDynamics(body, -1, lateralFriction=self._robot_params.lateral_friction, physicsClientId=cid)
        self._robot_id = body

    # ------------------------------------------------------------- simulation

    def drive(self, speed: float, turn_rate: float) -> None:
        """Kinematic mode: set the robot's planar velocity for the next physics step.

        ``speed`` is forward velocity in m/s and ``turn_rate`` is yaw rate in
        rad/s. The velocity is overwritten directly, so mass and friction have
        no effect. The command is re-applied on every call, so call it once per step.
        """
        robot = self._require_robot()
        cid = self.client_id
        _, orientation = p.getBasePositionAndOrientation(robot, physicsClientId=cid)
        yaw = p.getEulerFromQuaternion(orientation)[2]
        p.resetBaseVelocity(
            robot,
            linearVelocity=[speed * math.cos(yaw), speed * math.sin(yaw), 0.0],
            angularVelocity=[0.0, 0.0, turn_rate],
            physicsClientId=cid,
        )

    def drive_force(self, speed: float, turn_rate: float) -> None:
        """Force mode: track a forward speed (m/s) and yaw rate (rad/s) with tyre forces.

        A proportional controller asks for a forward force, capped at
        ``MAX_DRIVE_FORCE``, and a yaw torque, capped at the same force times
        ``HALF_TRACK``. The tyres also push sideways to cancel side-slip. Forward
        and sideways force together cannot exceed the grip
        ``lateral_friction * mass * g``, and the torque cannot exceed grip times
        ``HALF_TRACK``. Heavier robots therefore accelerate more slowly, and on low
        friction the robot drifts in turns and brakes slowly. PyBullet clears
        external forces after every physics step, so call this once per step.
        """
        robot = self._require_robot()
        cid = self.client_id
        position, orientation = p.getBasePositionAndOrientation(robot, physicsClientId=cid)
        yaw = p.getEulerFromQuaternion(orientation)[2]
        (vx, vy, _), (_, _, yaw_rate) = p.getBaseVelocity(robot, physicsClientId=cid)
        cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
        forward = vx * cos_yaw + vy * sin_yaw
        sideways = -vx * sin_yaw + vy * cos_yaw

        params = self._robot_params
        grip = params.lateral_friction * params.mass * -self.gravity
        f_forward = _clip(SPEED_GAIN * (speed - forward), MAX_DRIVE_FORCE)
        f_side = -params.mass * sideways / self.timestep  # stops all side-slip if grip allows
        total = math.hypot(f_forward, f_side)
        if total > grip:
            f_forward *= grip / total
            f_side *= grip / total
        torque = _clip(YAW_GAIN * (turn_rate - yaw_rate), min(MAX_DRIVE_FORCE, grip) * HALF_TRACK)

        force = [f_forward * cos_yaw - f_side * sin_yaw, f_forward * sin_yaw + f_side * cos_yaw, 0.0]
        p.applyExternalForce(robot, -1, force, position, p.WORLD_FRAME, physicsClientId=cid)
        p.applyExternalTorque(robot, -1, [0.0, 0.0, torque], p.WORLD_FRAME, physicsClientId=cid)

    def push(self, fx: float, fy: float) -> None:
        """Apply a horizontal force (N, world frame) at the robot's centre for the next physics step."""
        robot = self._require_robot()
        position, _ = p.getBasePositionAndOrientation(robot, physicsClientId=self.client_id)
        p.applyExternalForce(robot, -1, [fx, fy, 0.0], position, p.WORLD_FRAME, physicsClientId=self.client_id)

    def step(self, n: int = 1) -> None:
        """Advance the physics by ``n`` steps of ``timestep`` seconds."""
        if n < 1:
            raise ValueError("n must be at least 1")
        cid = self.client_id
        for _ in range(n):
            p.stepSimulation(physicsClientId=cid)

    # ------------------------------------------------------------ observation

    def robot_pose(self) -> Pose2D:
        robot = self._require_robot()
        position, orientation = p.getBasePositionAndOrientation(robot, physicsClientId=self.client_id)
        yaw = p.getEulerFromQuaternion(orientation)[2]
        return Pose2D(x=position[0], y=position[1], yaw=yaw)

    def robot_velocity(self) -> tuple[float, float]:
        """Forward speed (m/s) and yaw rate (rad/s), measured in the robot frame."""
        linear, angular = p.getBaseVelocity(self._require_robot(), physicsClientId=self.client_id)
        yaw = self.robot_pose().yaw
        return linear[0] * math.cos(yaw) + linear[1] * math.sin(yaw), angular[2]

    def robot_tilt(self) -> float:
        """Angle between the robot's up axis and vertical, in degrees (NaN if the state is NaN)."""
        _, orientation = p.getBasePositionAndOrientation(self._require_robot(), physicsClientId=self.client_id)
        return math.degrees(math.acos(np.clip(p.getMatrixFromQuaternion(orientation)[8], -1.0, 1.0)))

    def touching_walls(self) -> bool:
        """True if the robot is in contact with any wall or obstacle."""
        robot = self._require_robot()
        contacts = p.getContactPoints(bodyA=robot, physicsClientId=self.client_id)
        return any(contact[2] in self._wall_ids for contact in contacts)

    def raycast(self, num_beams: int, max_range: float, fov: float = 2.0 * math.pi) -> np.ndarray:
        """Cast ``num_beams`` rays evenly spread across ``fov`` around the heading.

        Returns distances from the robot centre, one per beam, clipped to
        ``max_range``. A beam that hits nothing reports ``max_range``.
        """
        if num_beams < 1:
            raise ValueError("num_beams must be at least 1")
        if max_range <= 0.0:
            raise ValueError("max_range must be positive")

        robot = self._require_robot()
        pose = self.robot_pose()
        offset = math.hypot(ROBOT_HALF_EXTENTS[0], ROBOT_HALF_EXTENTS[1]) + _RAY_CLEARANCE
        z = ROBOT_HALF_EXTENTS[2]

        if num_beams == 1:
            relative = np.zeros(1)
        else:
            relative = np.linspace(-fov / 2.0, fov / 2.0, num_beams)
        headings = pose.yaw + relative

        ray_from: list[list[float]] = []
        ray_to: list[list[float]] = []
        for heading in headings:
            dx, dy = math.cos(heading), math.sin(heading)
            sx, sy = pose.x + offset * dx, pose.y + offset * dy
            ray_from.append([sx, sy, z])
            ray_to.append([sx + max_range * dx, sy + max_range * dy, z])

        results = p.rayTestBatch(ray_from, ray_to, physicsClientId=self.client_id)

        distances = np.full(num_beams, max_range, dtype=float)
        for i, (hit_id, _, fraction, *_rest) in enumerate(results):
            if hit_id < 0 or hit_id == robot:
                continue
            distances[i] = min(max_range, offset + fraction * max_range)
        return distances

    # --------------------------------------------------------------- plumbing

    def _require_robot(self) -> int:
        if self._robot_id is None:
            raise RuntimeError("no robot in the scene; call load() first")
        return self._robot_id

    def close(self) -> None:
        if self._cid is not None:
            p.disconnect(self._cid)
            self._cid = None

    def __enter__(self) -> World:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def _clip(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))
