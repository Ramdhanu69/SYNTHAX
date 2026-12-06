"""A scripted drone autopilot: plan on the coarse 3D grid, smooth, then fly the path with cascaded control.

Planning: A* over 26-connected grid cells whose centres keep ``INFLATION`` from every box, the floor, the
walls and the ceiling; climbing and cells close to obstacles cost extra. The cell path is shortened by greedy
line-of-sight checks against the exact boxes, resampled every ``SPACING`` and given a speed profile that
slows for corners, narrow gaps and the goal.

Flying: carrot following gives a velocity, a velocity loop gives an acceleration, the acceleration gives the
roll, pitch and thrust, and an attitude loop gives the body rates: the world's normalised input.
Everything is plain numpy and deterministic.
"""

from __future__ import annotations

import heapq
import math

import numpy as np

from .scenes import GRID, DroneScene, cell_of, occupancy, takeoff_point
from .world import GRAVITY, MAX_RATE, RADIUS

INFLATION = RADIUS + 0.13  # m, hard clearance of the plan
SOFT = 0.6  # m, cells this close to obstacles cost extra
SOFT_COST = 2.0  # extra cost per metre inside the soft zone
CLIMB_COST = 1.5  # vertical metres cost this much more
SPACING = 0.1  # m, resampled path
CRUISE = 1.5  # m/s
GAP_SPEED = 0.6  # m/s where the path passes close to a box
GAP_CLEARANCE = 0.5  # m, box distance that counts as a gap
CORNER_ACCEL = 1.2  # m/s^2, lateral acceleration allowed in turns
BRAKE = 0.8  # m/s^2, planned deceleration
LOOKAHEAD = 0.6  # m
VEL_GAIN = 2.5  # 1/s
ATT_GAIN = 8.0  # 1/s
YAW_GAIN = 2.0  # 1/s
MAX_TILT = 0.6  # rad
MAX_ACCEL = (4.0, 3.0, 4.0)  # m/s^2: horizontal, down, up
LANDING_DISTANCE = 2.0  # m of path left
TAKEOFF_MARGIN = 0.25  # m below the takeoff height

TAKING_OFF = "taking off"
FLYING = "flying to the goal"
GAP = "slowing for a gap"
LANDING = "landing"
ARRIVED = "arrived"
NO_ROUTE = "no route to the goal"


def _box_arrays(scene: DroneScene) -> tuple[np.ndarray, np.ndarray]:
    lo = np.array([(b.center[0] - b.half[0], b.center[1] - b.half[1], b.z0) for b in scene.boxes]).reshape(-1, 3)
    hi = np.array([(b.center[0] + b.half[0], b.center[1] + b.half[1], b.z1) for b in scene.boxes]).reshape(-1, 3)
    return lo, hi


def box_distance(points: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Distance from each point (n, 3) to the nearest box; ``inf`` without boxes."""
    if len(lo) == 0:
        return np.full(len(points), np.inf)
    gap = np.maximum(np.maximum(lo[None] - points[:, None], points[:, None] - hi[None]), 0.0)
    return np.sqrt((gap**2).sum(axis=2)).min(axis=1)


def _shell_distance(points: np.ndarray, size: tuple[float, float, float]) -> np.ndarray:
    return np.minimum(points, np.asarray(size) - points).min(axis=1)


def _nearest_free(blocked: np.ndarray, cell: tuple[int, int, int]) -> tuple[int, int, int] | None:
    if not blocked[cell]:
        return cell
    free = np.argwhere(~blocked)
    if len(free) == 0:
        return None
    return tuple(int(v) for v in free[np.argmin(((free - np.asarray(cell)) ** 2).sum(axis=1))])  # type: ignore[return-value]


def astar(blocked: np.ndarray, soft: np.ndarray, start: tuple[int, int, int], goal: tuple[int, int, int]) -> list[tuple[int, int, int]] | None:
    """Cheapest 26-connected cell path from ``start`` to ``goal`` avoiding ``blocked``; None when there is none."""
    nx, ny, nz = blocked.shape
    moves = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) if (dx, dy, dz) != (0, 0, 0)]
    costs = [GRID * math.sqrt(dx * dx + dy * dy + (CLIMB_COST * dz) ** 2) for dx, dy, dz in moves]
    extra = soft.ravel() * (SOFT_COST * GRID)
    flat_blocked = blocked.ravel()
    strides = (ny * nz, nz, 1)
    offsets = [dx * strides[0] + dy * strides[1] + dz for dx, dy, dz in moves]
    gx, gy, gz = goal

    def flat(c: tuple[int, int, int]) -> int:
        return c[0] * strides[0] + c[1] * strides[1] + c[2]

    def h(i: int) -> float:
        x, rest = divmod(i, strides[0])
        y, z = divmod(rest, nz)
        return GRID * math.sqrt((x - gx) ** 2 + (y - gy) ** 2 + (z - gz) ** 2)

    s, g = flat(start), flat(goal)
    best = {s: 0.0}
    parent = {s: -1}
    heap = [(h(s), 0.0, s)]
    done = set()
    while heap:
        _, cost, i = heapq.heappop(heap)
        if i == g:
            path = []
            while i != -1:
                x, rest = divmod(i, strides[0])
                path.append((x, *divmod(rest, nz)))
                i = parent[i]
            return path[::-1]
        if i in done:
            continue
        done.add(i)
        x, rest = divmod(i, strides[0])
        y, z = divmod(rest, nz)
        for (dx, dy, dz), off, step in zip(moves, offsets, costs):
            if not (0 <= x + dx < nx and 0 <= y + dy < ny and 0 <= z + dz < nz):
                continue
            j = i + off
            if flat_blocked[j]:
                continue
            c = cost + step + extra[j]
            if c < best.get(j, math.inf):
                best[j] = c
                parent[j] = i
                heapq.heappush(heap, (c + h(j), c, j))
    return None


class Autopilot:
    """Plans once for a scene, then ``act(state)`` returns the normalised input for the drone world."""

    def __init__(self, scene: DroneScene) -> None:
        self.scene = scene
        self._lo, self._hi = _box_arrays(scene)
        self.status = TAKING_OFF
        self._index = 0
        self._yaw = scene.start[3]
        self.waypoints = self._plan()
        if self.waypoints is None:
            self.status = NO_ROUTE
            self.path = np.zeros((0, 3))
            self.speeds = np.zeros(0)
            self.gaps = np.zeros(0, dtype=bool)
        else:
            self.path, self.speeds, self.gaps = self._profile(self.waypoints)

    # -------------------------------------------------------------- planning

    def _clear(self, points: np.ndarray) -> bool:
        return bool(
            (box_distance(points, self._lo, self._hi) > INFLATION).all()
            and (_shell_distance(points, self.scene.size) > INFLATION).all()
        )

    def _plan(self) -> np.ndarray | None:
        scene = self.scene
        blocked = occupancy(scene, INFLATION)
        soft = occupancy(scene, SOFT) & ~blocked
        takeoff = takeoff_point(scene)
        start = _nearest_free(blocked, cell_of(takeoff, blocked.shape))
        goal = _nearest_free(blocked, cell_of(scene.goal, blocked.shape))
        if start is None or goal is None:
            return None
        cells = astar(blocked, soft, start, goal)
        if cells is None:
            return None
        points = [np.asarray(takeoff)] + [(np.asarray(c) + 0.5) * GRID for c in cells] + [np.asarray(scene.goal, dtype=float)]
        kept = [points[0]]
        i = 0
        while i < len(points) - 1:
            j = len(points) - 1
            while j > i + 1 and not self._clear(self._samples(points[i], points[j])):
                j -= 1
            kept.append(points[j])
            i = j
        return np.array([scene.start[:3]] + kept, dtype=float)

    @staticmethod
    def _samples(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        n = max(2, int(math.ceil(np.linalg.norm(b - a) / 0.05)) + 1)
        return a + np.linspace(0.0, 1.0, n)[:, None] * (b - a)

    def _profile(self, waypoints: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        pieces = []
        for a, b in zip(waypoints[:-1], waypoints[1:]):
            n = max(1, int(math.ceil(np.linalg.norm(b - a) / SPACING)))
            pieces.append(a + np.arange(n)[:, None] / n * (b - a))
        path = np.vstack(pieces + [waypoints[-1:]])
        # Turn angle over a window of +-0.5 m gives the corner speed: v^2 = a * r, r ~ window / angle.
        k = int(round(0.5 / SPACING))
        idx = np.arange(len(path))
        before = path[np.maximum(idx - k, 0)]
        after = path[np.minimum(idx + k, len(path) - 1)]
        u = path - before
        w = after - path
        nu = np.linalg.norm(u, axis=1)
        nw = np.linalg.norm(w, axis=1)
        cos = np.where((nu > 1e-9) & (nw > 1e-9), (u * w).sum(axis=1) / np.maximum(nu * nw, 1e-12), 1.0)
        angle = np.arccos(np.clip(cos, -1.0, 1.0))
        corner = np.sqrt(CORNER_ACCEL * 0.5 / np.maximum(angle, 1e-6))
        gaps = box_distance(path, self._lo, self._hi) < GAP_CLEARANCE
        speeds = np.minimum(np.minimum(corner, CRUISE), np.where(gaps, GAP_SPEED, CRUISE))
        # Ease into gaps and to a stop at the goal: a backward pass with the planned deceleration.
        speeds[-1] = 0.0
        step = np.linalg.norm(np.diff(path, axis=0), axis=1)
        for i in range(len(path) - 2, -1, -1):
            speeds[i] = min(speeds[i], math.sqrt(speeds[i + 1] ** 2 + 2.0 * BRAKE * step[i]))
        return path, speeds, gaps

    # ---------------------------------------------------------------- flying

    def remaining(self) -> float:
        """Path length (m) from the drone's place on the path to the goal."""
        if len(self.path) == 0:
            return math.inf
        return float(np.linalg.norm(np.diff(self.path[self._index :], axis=0), axis=1).sum())

    def act(self, state) -> np.ndarray:
        """Normalised (thrust, roll rate, pitch rate, yaw rate) for a ``DroneState``; updates ``status``."""
        pos = np.asarray(state.position, dtype=float)
        vel = np.asarray(state.velocity, dtype=float)
        roll, pitch, yaw = state.attitude
        goal = np.asarray(self.scene.goal, dtype=float)
        if len(self.path) == 0:
            wanted_v = -vel  # no route: hold position
        elif np.linalg.norm(goal - pos) < self.scene.goal_radius:
            self.status = ARRIVED
            wanted_v = np.clip(1.5 * (goal - pos), -0.5, 0.5)
        else:
            window = self.path[self._index : self._index + 30]
            self._index += int(np.argmin(np.linalg.norm(window - pos, axis=1)))
            ahead = min(self._index + int(round(LOOKAHEAD / SPACING)), len(self.path) - 1)
            carrot = self.path[ahead]
            to = carrot - pos
            dist = float(np.linalg.norm(to))
            speed = float(self.speeds[self._index : ahead + 1].min())
            if ahead == len(self.path) - 1:
                speed = min(max(speed, 0.3), 1.0 * dist)
            wanted_v = to / max(dist, 1e-6) * speed
            takeoff = self.waypoints[1]
            if self._index == 0 or pos[2] < takeoff[2] - TAKEOFF_MARGIN and np.linalg.norm(pos[:2] - takeoff[:2]) < 0.5:
                self.status = TAKING_OFF
            elif self.remaining() < LANDING_DISTANCE:
                self.status = LANDING
            elif self.gaps[self._index : ahead + 1].any():
                self.status = GAP
            else:
                self.status = FLYING
            if np.linalg.norm(wanted_v[:2]) > 0.3:
                self._yaw = math.atan2(wanted_v[1], wanted_v[0])
        return self._control(wanted_v, vel, roll, pitch, yaw)

    def _control(self, wanted_v: np.ndarray, vel: np.ndarray, roll: float, pitch: float, yaw: float) -> np.ndarray:
        acc = VEL_GAIN * (wanted_v - vel)
        horizontal = float(np.linalg.norm(acc[:2]))
        if horizontal > MAX_ACCEL[0]:
            acc[:2] *= MAX_ACCEL[0] / horizontal
        acc[2] = float(np.clip(acc[2], -MAX_ACCEL[1], MAX_ACCEL[2]))
        c, s = math.cos(yaw), math.sin(yaw)
        ax, ay = c * acc[0] + s * acc[1], -s * acc[0] + c * acc[1]
        up = GRAVITY + acc[2]
        norm = math.sqrt(ax * ax + ay * ay + up * up)
        want_pitch = float(np.clip(math.atan2(ax, up), -MAX_TILT, MAX_TILT))
        want_roll = float(np.clip(math.asin(np.clip(-ay / norm, -1.0, 1.0)), -MAX_TILT, MAX_TILT))
        # Thrust along the current body axis that gives the wanted vertical acceleration.
        tilt = max(math.cos(roll) * math.cos(pitch), 0.3)
        thrust = up / GRAVITY / tilt - 1.0
        yaw_error = (self._yaw - yaw + math.pi) % (2.0 * math.pi) - math.pi
        rates = np.array([ATT_GAIN * (want_roll - roll), ATT_GAIN * (want_pitch - pitch), YAW_GAIN * yaw_error])
        return np.clip(np.r_[thrust, rates / np.asarray(MAX_RATE)], -1.0, 1.0)
