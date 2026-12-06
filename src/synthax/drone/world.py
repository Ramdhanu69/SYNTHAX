"""Headless PyBullet world with one box-shaped quadcopter, static box obstacles, a floor and a closed arena.

The caller sends a normalised input (collective thrust, roll rate, pitch rate, yaw rate), each in [-1, 1].
A rate controller inside the world turns it into a body-axis thrust and torques at every physics step, so
any input gives bounded, well-damped body rates. Physics runs at 240 Hz; ``step`` advances one 30 Hz
control step (8 physics steps). Nothing in the world draws random numbers: the same scene and the same
inputs give the same trajectory.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from types import TracebackType

import numpy as np
import pybullet as p

PHYSICS_HZ = 240
CONTROL_HZ = 30
SUBSTEPS = PHYSICS_HZ // CONTROL_HZ
GRAVITY = 9.81

MASS = 0.6  # kg
ARM = 0.12  # m, centre to rotor
HALF_EXTENTS = (ARM, ARM, 0.04)  # m, collision box
RADIUS = math.hypot(ARM, ARM)  # m, horizontal reach of the box corners
HOVER_THRUST = 0.0  # normalised input that holds the weight
MAX_THRUST = 2.0 * MASS * GRAVITY  # N, at input +1; input -1 is zero thrust
MAX_RATE = (4.0, 4.0, 2.0)  # rad/s, roll, pitch and yaw rate at input +-1
RATE_GAIN = 25.0  # 1/s, inner rate loop
MAX_TORQUE = 0.4  # N m per axis
DRAG = 0.15  # N per m/s, linear air drag
REST_Z = HALF_EXTENTS[2]  # centre height resting on the floor
AIRBORNE_Z = REST_Z + 0.15  # above this once, floor contact counts as a crash
WALL = 0.3  # m, arena wall thickness
_RAY_OFFSET = RADIUS + 0.02  # m

FLOOR = "floor"
ARENA = "arena"  # arena walls and ceiling


@dataclass(frozen=True)
class Box3:
    """An axis-aligned static box: centre ``(x, y)``, half sizes ``(hx, hy)``, from height ``z0`` to ``z1``."""

    id: str
    kind: str
    center: tuple[float, float]
    half: tuple[float, float]
    z0: float
    z1: float


@dataclass(frozen=True)
class DroneState:
    position: tuple[float, float, float]  # m, world
    velocity: tuple[float, float, float]  # m/s, world
    attitude: tuple[float, float, float]  # roll, pitch, yaw (rad)
    rates: tuple[float, float, float]  # body rates p, q, r (rad/s)
    rotation: np.ndarray  # 3x3, body to world


class DroneWorld:
    """One PyBullet DIRECT client holding a closed arena ``[0, sx] x [0, sy] x [0, sz]`` and one drone."""

    def __init__(self) -> None:
        self._cid: int | None = p.connect(p.DIRECT)
        self.size: tuple[float, float, float] = (1.0, 1.0, 1.0)
        self.boxes: tuple[Box3, ...] = ()
        self.start: tuple[float, float, float, float] = (0.5, 0.5, REST_Z, 0.0)
        self.body = -1
        self.airborne = False
        self._names: dict[int, str] = {}
        self._inertia = np.zeros(3)

    @property
    def client_id(self) -> int:
        if self._cid is None:
            raise RuntimeError("DroneWorld is closed")
        return self._cid

    def load(
        self,
        size: Sequence[float],
        boxes: Sequence[Box3],
        start: Sequence[float],
    ) -> None:
        """Build the arena of ``size`` (m), the ``boxes`` and the drone at ``start`` ``(x, y, z, yaw)``."""
        sx, sy, sz = (float(v) for v in size)
        if min(sx, sy, sz) <= 0.0:
            raise ValueError("arena size must be positive")
        self.size = (sx, sy, sz)
        self.boxes = tuple(boxes)
        self.start = tuple(float(v) for v in start)  # type: ignore[assignment]
        self.reset()

    def reset(self) -> None:
        """Rebuild the loaded arena with the drone at rest at its start."""
        cid = self.client_id
        p.resetSimulation(physicsClientId=cid)
        p.setGravity(0.0, 0.0, -GRAVITY, physicsClientId=cid)
        p.setTimeStep(1.0 / PHYSICS_HZ, physicsClientId=cid)
        self._names = {}
        floor = p.createMultiBody(0.0, p.createCollisionShape(p.GEOM_PLANE, physicsClientId=cid), physicsClientId=cid)
        self._names[floor] = FLOOR
        sx, sy, sz = self.size
        t = WALL
        for cx, cy, cz, hx, hy, hz in (
            (-t / 2, sy / 2, sz / 2, t / 2, sy / 2 + t, sz / 2),
            (sx + t / 2, sy / 2, sz / 2, t / 2, sy / 2 + t, sz / 2),
            (sx / 2, -t / 2, sz / 2, sx / 2, t / 2, sz / 2),
            (sx / 2, sy + t / 2, sz / 2, sx / 2, t / 2, sz / 2),
            (sx / 2, sy / 2, sz + t / 2, sx / 2 + t, sy / 2 + t, t / 2),
        ):
            self._names[self._static(cx, cy, cz, hx, hy, hz)] = ARENA
        for b in self.boxes:
            hz = (b.z1 - b.z0) / 2.0
            self._names[self._static(b.center[0], b.center[1], b.z0 + hz, b.half[0], b.half[1], hz)] = b.id
        x, y, z, yaw = self.start
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=list(HALF_EXTENTS), physicsClientId=cid)
        self.body = p.createMultiBody(
            MASS,
            shape,
            basePosition=[x, y, z],
            baseOrientation=p.getQuaternionFromEuler([0.0, 0.0, yaw]),
            physicsClientId=cid,
        )
        # Drag is applied explicitly so the motion does not depend on PyBullet's damping defaults.
        p.changeDynamics(self.body, -1, linearDamping=0.0, angularDamping=0.0, lateralFriction=0.5, physicsClientId=cid)
        self._inertia = np.array(p.getDynamicsInfo(self.body, -1, physicsClientId=cid)[2], dtype=float)
        self.airborne = z > AIRBORNE_Z

    def _static(self, cx: float, cy: float, cz: float, hx: float, hy: float, hz: float) -> int:
        cid = self.client_id
        shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, hz], physicsClientId=cid)
        return p.createMultiBody(0.0, shape, basePosition=[cx, cy, cz], physicsClientId=cid)

    # ------------------------------------------------------------- simulation

    def step(self, action: Sequence[float]) -> None:
        """Hold one normalised input for one control step (``SUBSTEPS`` physics steps)."""
        a = np.clip(np.asarray(action, dtype=float).reshape(4), -1.0, 1.0)
        a = np.nan_to_num(a)
        thrust = (a[0] + 1.0) / 2.0 * MAX_THRUST
        wanted = a[1:] * np.asarray(MAX_RATE)
        cid = self.client_id
        for _ in range(SUBSTEPS):
            position, quat = p.getBasePositionAndOrientation(self.body, physicsClientId=cid)
            velocity, omega = p.getBaseVelocity(self.body, physicsClientId=cid)
            rot = np.array(p.getMatrixFromQuaternion(quat), dtype=float).reshape(3, 3)
            rates = rot.T @ np.asarray(omega)
            torque_body = np.clip(self._inertia * RATE_GAIN * (wanted - rates), -MAX_TORQUE, MAX_TORQUE)
            force = rot[:, 2] * thrust - DRAG * np.asarray(velocity)
            p.applyExternalForce(self.body, -1, force.tolist(), position, p.WORLD_FRAME, physicsClientId=cid)
            p.applyExternalTorque(self.body, -1, (rot @ torque_body).tolist(), p.WORLD_FRAME, physicsClientId=cid)
            p.stepSimulation(physicsClientId=cid)
            if position[2] > AIRBORNE_Z:
                self.airborne = True

    # ------------------------------------------------------------ observation

    def state(self) -> DroneState:
        cid = self.client_id
        position, quat = p.getBasePositionAndOrientation(self.body, physicsClientId=cid)
        velocity, omega = p.getBaseVelocity(self.body, physicsClientId=cid)
        rot = np.array(p.getMatrixFromQuaternion(quat), dtype=float).reshape(3, 3)
        rates = rot.T @ np.asarray(omega)
        return DroneState(
            position=tuple(position),
            velocity=tuple(velocity),
            attitude=tuple(p.getEulerFromQuaternion(quat)),
            rates=(float(rates[0]), float(rates[1]), float(rates[2])),
            rotation=rot,
        )

    def snapshot(self) -> dict[str, tuple[float, float, float]]:
        """The drone's ground pose, ``{"drone": (x, y, yaw)}``, as traces record bodies."""
        s = self.state()
        return {"drone": (s.position[0], s.position[1], s.attitude[2])}

    def contacts(self) -> tuple[str, ...]:
        """Names of the bodies the drone touches: ``"floor"``, ``"arena"`` or box ids."""
        names: dict[str, None] = {}
        for c in p.getContactPoints(bodyA=self.body, physicsClientId=self.client_id):
            names[self._names.get(c[2], "?")] = None
        return tuple(names)

    def collision(self) -> str | None:
        """What the drone crashed into, or None. The floor counts only after the drone has been airborne."""
        for name in self.contacts():
            if name != FLOOR or self.airborne:
                return name
        return None

    def raycast(self, directions: np.ndarray, max_range: float) -> np.ndarray:
        """Distances (m) from the drone centre along world-frame unit ``directions`` (n, 3), capped at ``max_range``."""
        origin = np.asarray(p.getBasePositionAndOrientation(self.body, physicsClientId=self.client_id)[0])
        d = np.asarray(directions, dtype=float)
        # Rays start just outside the drone's own box: a ray test reports only the nearest hit.
        start = origin + d * _RAY_OFFSET
        results = p.rayTestBatch(start.tolist(), (start + d * max_range).tolist(), physicsClientId=self.client_id)
        out = np.full(len(d), float(max_range))
        for i, (hit, _link, fraction, *_rest) in enumerate(results):
            if hit >= 0 and hit != self.body:
                out[i] = min(max_range, _RAY_OFFSET + fraction * max_range)
        return out

    # --------------------------------------------------------------- plumbing

    def close(self) -> None:
        if self._cid is not None:
            p.disconnect(self._cid)
            self._cid = None

    def __enter__(self) -> DroneWorld:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()
