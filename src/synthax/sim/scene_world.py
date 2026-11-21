"""Headless PyBullet world for a ``Scene``: static obstacles, an ego vehicle and actors.

Built beside the frozen ``synthax.engine.World`` and deliberately copying its
PyBullet calls (``_reset_scene``, ``_add_static_box``, ``push``, ``raycast``), so a
scene made from a generated level creates the same bodies in the same order and
simulates bit-identically. The frozen world never changes, so the copy cannot drift.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from types import TracebackType
from typing import Any

import numpy as np
import pybullet as p

from synthax.engine.geometry import Pose2D
from synthax.scene.schema import Obstacle, Scene

from .vehicles import Vehicle, make_vehicle

EGO = "ego"
_RAY_CLEARANCE = 0.01  # engine.world._RAY_CLEARANCE


class SceneWorld:
    """One PyBullet DIRECT client holding one scene. Vehicles are addressed by id:
    ``"ego"`` for the ego vehicle, the scene's actor ids for the actors."""

    def __init__(self, timestep: float = 1.0 / 240.0, gravity: float = -9.81) -> None:
        if timestep <= 0.0:
            raise ValueError("timestep must be positive")
        self.timestep = timestep
        self.gravity = gravity
        self._cid: int | None = p.connect(p.DIRECT)
        self.scene: Scene | None = None
        self.vehicles: dict[str, Vehicle] = {}
        self._static: dict[int, str] = {}  # body id -> obstacle id
        self._vehicle_bodies: dict[int, str] = {}  # body id -> vehicle id
        self._ego_overrides: dict[str, Any] = {}
        self._reset_scene()

    # ------------------------------------------------------------------ setup

    @property
    def client_id(self) -> int:
        if self._cid is None:
            raise RuntimeError("SceneWorld is closed")
        return self._cid

    def _reset_scene(self) -> None:
        cid = self.client_id
        p.resetSimulation(physicsClientId=cid)
        p.setGravity(0.0, 0.0, self.gravity, physicsClientId=cid)
        p.setTimeStep(self.timestep, physicsClientId=cid)
        ground = p.createCollisionShape(p.GEOM_PLANE, physicsClientId=cid)
        ground_id = p.createMultiBody(0.0, ground, physicsClientId=cid)
        p.changeDynamics(ground_id, -1, lateralFriction=0.0, physicsClientId=cid)
        self.vehicles = {}
        self._static = {}
        self._vehicle_bodies = {}
        self.despawned: set[str] = set()

    def load(self, scene: Scene, **ego_overrides: Any) -> None:
        """Replace the current scene. Bodies are created in ``World.load`` order: ground,
        boundary walls and obstacles in scene order, the ego, then the actors in scene order.
        ``ego_overrides`` replace entries of the ego's vehicle parameters."""
        ids = [a.id for a in scene.actors]
        if EGO in ids:
            raise ValueError(f"actor id {EGO!r} is reserved for the ego vehicle")
        vehicles = {EGO: make_vehicle(scene.ego.vehicle, **ego_overrides)}
        vehicles.update((a.id, make_vehicle(a.vehicle)) for a in scene.actors)
        self._reset_scene()
        self.scene = scene
        self._ego_overrides = dict(ego_overrides)
        for obstacle in scene.static_obstacles():
            self._add_static(obstacle)
        poses = [scene.ego.pose] + [a.pose for a in scene.actors]
        for (vid, vehicle), pose in zip(vehicles.items(), poses):
            body = vehicle.spawn(self.client_id, Pose2D(*pose))
            self._vehicle_bodies[body] = vid
        self.vehicles = vehicles

    def reset(self) -> None:
        """Rebuild the loaded scene, returning every vehicle to its start pose."""
        if self.scene is None:
            raise RuntimeError("no scene loaded; call load() first")
        self.load(self.scene, **self._ego_overrides)

    def _add_static(self, o: Obstacle) -> None:
        cid = self.client_id
        h = o.height / 2.0
        if o.shape == "box":
            hx, hy = o.half_extents  # type: ignore[misc]
            shape = p.createCollisionShape(p.GEOM_BOX, halfExtents=[hx, hy, h], physicsClientId=cid)
        else:
            shape = p.createCollisionShape(p.GEOM_CYLINDER, radius=o.radius, height=o.height, physicsClientId=cid)
        # For yaw 0 this quaternion is exactly PyBullet's default, as World._add_static_box uses.
        body = p.createMultiBody(
            0.0,
            shape,
            basePosition=[o.center[0], o.center[1], h],
            baseOrientation=p.getQuaternionFromEuler([0.0, 0.0, o.yaw]),
            physicsClientId=cid,
        )
        self._static[body] = o.id

    # ------------------------------------------------------------- simulation

    @property
    def ego(self) -> Vehicle:
        return self.vehicles[EGO]

    def actuate(self, vid: str, command: Sequence[float]) -> None:
        """Send one physical command to a vehicle for the next physics step."""
        self.vehicles[vid].actuate(command, self.timestep, self.gravity)

    def push(self, vid: str, fx: float, fy: float) -> None:
        """Apply a horizontal force (N, world frame) at a vehicle's centre for the next physics step."""
        body = self.vehicles[vid].body
        position, _ = p.getBasePositionAndOrientation(body, physicsClientId=self.client_id)
        p.applyExternalForce(body, -1, [fx, fy, 0.0], position, p.WORLD_FRAME, physicsClientId=self.client_id)

    def despawn(self, vid: str) -> None:
        """Freeze a vehicle far outside the bounds with collisions disabled.

        It stays in ``vehicles`` and ``snapshot`` (at its far pose) but can no longer be
        touched, and it is far beyond any LiDAR range. ``reset`` or ``load`` brings it back.
        """
        if vid == EGO:
            raise ValueError("the ego vehicle cannot be despawned")
        cid = self.client_id
        body = self.vehicles[vid].body
        # Spread despawned vehicles apart so they never overlap each other.
        far_x = self.scene.bounds.max[0] + 1000.0 + 10.0 * list(self.vehicles).index(vid)
        far_y = self.scene.bounds.max[1] + 1000.0
        p.resetBasePositionAndOrientation(body, [far_x, far_y, self.vehicles[vid].half_extents[2]], [0.0, 0.0, 0.0, 1.0], physicsClientId=cid)
        p.resetBaseVelocity(body, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0], physicsClientId=cid)
        p.changeDynamics(body, -1, mass=0.0, physicsClientId=cid)  # static: gravity no longer moves it
        p.setCollisionFilterGroupMask(body, -1, 0, 0, physicsClientId=cid)
        self.despawned.add(vid)

    def step(self, n: int = 1) -> None:
        """Advance the physics by ``n`` steps of ``timestep`` seconds."""
        if n < 1:
            raise ValueError("n must be at least 1")
        cid = self.client_id
        for _ in range(n):
            p.stepSimulation(physicsClientId=cid)

    # ------------------------------------------------------------ observation

    def pose(self, vid: str) -> Pose2D:
        return self.vehicles[vid].pose()

    def velocity(self, vid: str) -> tuple[float, float]:
        """Forward speed (m/s) and yaw rate (rad/s) in the vehicle frame."""
        return self.vehicles[vid].velocity()

    def body_name(self, body: int) -> str | None:
        """Obstacle or vehicle id of a body; None for the ground or no body."""
        return self._static.get(body, self._vehicle_bodies.get(body))

    def contacts(self, vid: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """Ids of the static bodies and of the other vehicles this vehicle touches (the ground is ignored)."""
        body = self.vehicles[vid].body
        static: dict[str, None] = {}
        vehicles: dict[str, None] = {}
        for contact in p.getContactPoints(bodyA=body, physicsClientId=self.client_id):
            other = contact[2]
            if other in self._static:
                static[self._static[other]] = None
            elif other in self._vehicle_bodies:
                vehicles[self._vehicle_bodies[other]] = None
        return tuple(static), tuple(vehicles)

    def raycast(
        self, vid: str, num_beams: int, max_range: float, fov: float = 2.0 * math.pi
    ) -> tuple[np.ndarray, np.ndarray]:
        """``World.raycast`` from a vehicle: distances from its centre and the hit body ids.

        Every body except the casting vehicle can be hit. A beam that hits nothing
        reports ``max_range`` and body id -1.
        """
        if num_beams < 1:
            raise ValueError("num_beams must be at least 1")
        if max_range <= 0.0:
            raise ValueError("max_range must be positive")

        vehicle = self.vehicles[vid]
        pose = vehicle.pose()
        hx, hy, hz = vehicle.half_extents
        offset = math.hypot(hx, hy) + _RAY_CLEARANCE
        z = hz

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
        hits = np.full(num_beams, -1, dtype=int)
        for i, (hit_id, _, fraction, *_rest) in enumerate(results):
            if hit_id < 0 or hit_id == vehicle.body:
                continue
            distances[i] = min(max_range, offset + fraction * max_range)
            hits[i] = hit_id
        return distances, hits

    def snapshot(self) -> dict[str, tuple[float, float, float]]:
        """Pose ``(x, y, yaw)`` of every vehicle (the only dynamic bodies), by vehicle id."""
        out = {}
        for vid, vehicle in self.vehicles.items():
            pose = vehicle.pose()
            out[vid] = (pose.x, pose.y, pose.yaw)
        return out

    # --------------------------------------------------------------- plumbing

    def close(self) -> None:
        if self._cid is not None:
            p.disconnect(self._cid)
            self._cid = None

    def __enter__(self) -> SceneWorld:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
