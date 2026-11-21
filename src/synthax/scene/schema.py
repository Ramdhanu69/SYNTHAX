"""Scene format version 1: frozen dataclasses with strict parsing.

Pure data. No PyBullet, no torch, no Gymnasium. ``from_dict`` checks structure,
types and sizes and names the JSON path of the first problem it finds (for
example ``obstacles[2].half_extents``). Rules that relate objects to each other
live in ``synthax.scene.io``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

FORMAT = "synthax-scene"
VERSION = 1

# Same values as engine.levels.WALL_THICKNESS and engine.world.WALL_HEIGHT; a test
# compares them, because this package must not import the engine.
WALL_THICKNESS = 0.3
DEFAULT_HEIGHT = 0.5

SHAPES = ("box", "cylinder")
VEHICLE_TYPES = ("diffdrive", "car", "pedestrian", "drone")
BEHAVIOR_TYPES = ("stationary", "constant_velocity", "waypoints", "policy")
ON_FINISH = ("stop", "despawn")
PATH_KINDS = ("lane",)

# behaviour type -> (required keys, optional keys), besides "type"
_BEHAVIOR_KEYS = {
    "stationary": ((), ()),
    "constant_velocity": (("speed",), ("start_delay",)),
    "waypoints": (("points", "speed"), ("loop", "on_finish", "start_delay", "follow_gap")),
    "policy": (("name",), ()),
}


class SceneError(ValueError):
    """A scene is malformed. The message starts with the JSON path."""


def _at(path: str, key: str | int) -> str:
    if isinstance(key, int):
        return f"{path}[{key}]"
    return f"{path}.{key}" if path else key


def _obj(d: Any, path: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> None:
    if not isinstance(d, dict):
        raise SceneError(f"{path or '<root>'}: expected an object")
    for key in d:
        if key not in required and key not in optional:
            raise SceneError(f"{_at(path, key)}: unknown key")
    for key in required:
        if key not in d:
            raise SceneError(f"{_at(path, key)}: missing key")


def _num(v: Any, path: str, *, positive: bool = False, nonneg: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SceneError(f"{path}: expected a number")
    v = float(v)
    if not math.isfinite(v):
        raise SceneError(f"{path}: must be finite")
    if positive and v <= 0.0:
        raise SceneError(f"{path}: must be positive")
    if nonneg and v < 0.0:
        raise SceneError(f"{path}: must not be negative")
    return v


def _vec(v: Any, path: str, n: int) -> tuple[float, ...]:
    if not isinstance(v, (list, tuple)) or len(v) != n:
        raise SceneError(f"{path}: expected {n} numbers")
    return tuple(_num(x, _at(path, i)) for i, x in enumerate(v))


def _points(v: Any, path: str, minimum: int) -> tuple[tuple[float, float], ...]:
    if not isinstance(v, (list, tuple)) or len(v) < minimum:
        raise SceneError(f"{path}: expected a list of at least {minimum} [x, y] points")
    return tuple(_vec(p, _at(path, i), 2) for i, p in enumerate(v))  # type: ignore[misc]


def _str(v: Any, path: str, *, nonempty: bool = False) -> str:
    if not isinstance(v, str) or (nonempty and not v):
        raise SceneError(f"{path}: expected {'a non-empty ' if nonempty else 'a '}string")
    return v


def _bool(v: Any, path: str) -> bool:
    if not isinstance(v, bool):
        raise SceneError(f"{path}: expected true or false")
    return v


def _choice(v: Any, path: str, choices: tuple[str, ...]) -> str:
    if not isinstance(v, str) or v not in choices:
        raise SceneError(f"{path}: must be one of {list(choices)}")
    return v


def _list(v: Any, path: str) -> list:
    if not isinstance(v, list):
        raise SceneError(f"{path}: expected a list")
    return v


def _json(v: Any, path: str) -> Any:
    """Copy of a free-form value (metadata, vehicle parameters); numbers must be finite."""
    if isinstance(v, dict):
        return {_str(k, path): _json(x, _at(path, k)) for k, x in v.items()}
    if isinstance(v, list):
        return [_json(x, _at(path, i)) for i, x in enumerate(v)]
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    return _num(v, path)


@dataclass(frozen=True)
class Bounds:
    min: tuple[float, float]
    max: tuple[float, float]
    walls: bool = True

    def to_dict(self) -> dict:
        return {"min": list(self.min), "max": list(self.max), "walls": self.walls}

    @classmethod
    def from_dict(cls, d: Any, path: str = "bounds") -> Bounds:
        _obj(d, path, ("min", "max", "walls"))
        return cls(
            min=_vec(d["min"], _at(path, "min"), 2),  # type: ignore[arg-type]
            max=_vec(d["max"], _at(path, "max"), 2),  # type: ignore[arg-type]
            walls=_bool(d["walls"], _at(path, "walls")),
        )


@dataclass(frozen=True)
class Obstacle:
    """A static box (``half_extents``, ``yaw``) or cylinder (``radius``) with a height."""

    id: str
    shape: str
    center: tuple[float, float]
    half_extents: tuple[float, float] | None = None
    radius: float | None = None
    yaw: float = 0.0
    height: float = DEFAULT_HEIGHT
    tag: str = ""

    def contains(self, x: float, y: float) -> bool:
        """True when the point is inside the shape or on its edge."""
        dx, dy = x - self.center[0], y - self.center[1]
        if self.shape == "cylinder":
            return math.hypot(dx, dy) <= self.radius  # type: ignore[operator]
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        hx, hy = self.half_extents  # type: ignore[misc]
        return abs(c * dx + s * dy) <= hx and abs(-s * dx + c * dy) <= hy

    def to_dict(self) -> dict:
        d: dict = {
            "id": self.id,
            "shape": self.shape,
            "center": list(self.center),
            "height": self.height,
            "tag": self.tag,
        }
        if self.shape == "box":
            d["half_extents"] = list(self.half_extents)  # type: ignore[arg-type]
            d["yaw"] = self.yaw
        else:
            d["radius"] = self.radius
        return d

    @classmethod
    def from_dict(cls, d: Any, path: str) -> Obstacle:
        if not isinstance(d, dict):
            raise SceneError(f"{path}: expected an object")
        shape = _choice(d.get("shape"), _at(path, "shape"), SHAPES)
        size = ("half_extents",) if shape == "box" else ("radius",)
        extra = ("yaw",) if shape == "box" else ()
        _obj(d, path, ("id", "shape", "center") + size, extra + ("height", "tag"))
        kw: dict = {}
        if shape == "box":
            kw["half_extents"] = _vec(d["half_extents"], _at(path, "half_extents"), 2)
            for i, h in enumerate(kw["half_extents"]):
                if h <= 0.0:
                    raise SceneError(f"{_at(_at(path, 'half_extents'), i)}: must be positive")
            kw["yaw"] = _num(d.get("yaw", 0.0), _at(path, "yaw"))
        else:
            kw["radius"] = _num(d["radius"], _at(path, "radius"), positive=True)
        return cls(
            id=_str(d["id"], _at(path, "id"), nonempty=True),
            shape=shape,
            center=_vec(d["center"], _at(path, "center"), 2),  # type: ignore[arg-type]
            height=_num(d.get("height", DEFAULT_HEIGHT), _at(path, "height"), positive=True),
            tag=_str(d.get("tag", ""), _at(path, "tag")),
            **kw,
        )


@dataclass(frozen=True)
class VehicleSpec:
    type: str
    params: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"type": self.type, "params": _json(self.params, "params")}

    @classmethod
    def from_dict(cls, d: Any, path: str) -> VehicleSpec:
        _obj(d, path, ("type",), ("params",))
        params = _json(d.get("params", {}), _at(path, "params"))
        if not isinstance(params, dict):
            raise SceneError(f"{_at(path, 'params')}: expected an object")
        return cls(type=_choice(d["type"], _at(path, "type"), VEHICLE_TYPES), params=params)


@dataclass(frozen=True)
class Goal:
    position: tuple[float, float]
    radius: float

    def to_dict(self) -> dict:
        return {"position": list(self.position), "radius": self.radius}

    @classmethod
    def from_dict(cls, d: Any, path: str) -> Goal:
        _obj(d, path, ("position", "radius"))
        return cls(
            position=_vec(d["position"], _at(path, "position"), 2),  # type: ignore[arg-type]
            radius=_num(d["radius"], _at(path, "radius"), positive=True),
        )


@dataclass(frozen=True)
class EgoSpec:
    vehicle: VehicleSpec
    pose: tuple[float, float, float]
    goal: Goal

    def to_dict(self) -> dict:
        return {"vehicle": self.vehicle.to_dict(), "pose": list(self.pose), "goal": self.goal.to_dict()}

    @classmethod
    def from_dict(cls, d: Any, path: str = "ego") -> EgoSpec:
        _obj(d, path, ("vehicle", "pose", "goal"))
        return cls(
            vehicle=VehicleSpec.from_dict(d["vehicle"], _at(path, "vehicle")),
            pose=_vec(d["pose"], _at(path, "pose"), 3),  # type: ignore[arg-type]
            goal=Goal.from_dict(d["goal"], _at(path, "goal")),
        )


@dataclass(frozen=True)
class Behavior:
    """What an actor does. Only the fields of its ``type`` are read and written."""

    type: str
    speed: float = 0.0
    points: tuple[tuple[float, float], ...] = ()
    loop: bool = False
    on_finish: str = "stop"
    start_delay: float = 0.0
    follow_gap: float = 0.0
    name: str = ""

    def to_dict(self) -> dict:
        required, optional = _BEHAVIOR_KEYS[self.type]
        d: dict = {"type": self.type}
        for key in required + optional:
            value = getattr(self, key)
            d[key] = [list(p) for p in value] if key == "points" else value
        return d

    @classmethod
    def from_dict(cls, d: Any, path: str) -> Behavior:
        if not isinstance(d, dict):
            raise SceneError(f"{path}: expected an object")
        kind = _choice(d.get("type"), _at(path, "type"), BEHAVIOR_TYPES)
        required, optional = _BEHAVIOR_KEYS[kind]
        _obj(d, path, ("type",) + required, optional)
        kw: dict = {}
        for key in required + optional:
            if key not in d:
                continue
            at = _at(path, key)
            v = d[key]
            if key == "points":
                kw[key] = _points(v, at, 1)
            elif key == "loop":
                kw[key] = _bool(v, at)
            elif key == "on_finish":
                kw[key] = _choice(v, at, ON_FINISH)
            elif key == "name":
                kw[key] = _str(v, at, nonempty=True)
            else:  # speed, start_delay, follow_gap
                kw[key] = _num(v, at, nonneg=True)
        return cls(type=kind, **kw)


@dataclass(frozen=True)
class ActorSpec:
    id: str
    vehicle: VehicleSpec
    pose: tuple[float, float, float]
    behavior: Behavior

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "vehicle": self.vehicle.to_dict(),
            "pose": list(self.pose),
            "behavior": self.behavior.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: Any, path: str) -> ActorSpec:
        _obj(d, path, ("id", "vehicle", "pose", "behavior"))
        return cls(
            id=_str(d["id"], _at(path, "id"), nonempty=True),
            vehicle=VehicleSpec.from_dict(d["vehicle"], _at(path, "vehicle")),
            pose=_vec(d["pose"], _at(path, "pose"), 3),  # type: ignore[arg-type]
            behavior=Behavior.from_dict(d["behavior"], _at(path, "behavior")),
        )


@dataclass(frozen=True)
class PathSpec:
    """A polyline of a given width (a lane, for example). Informational: not an obstacle."""

    id: str
    kind: str
    points: tuple[tuple[float, float], ...]
    width: float

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "points": [list(p) for p in self.points],
            "width": self.width,
        }

    @classmethod
    def from_dict(cls, d: Any, path: str) -> PathSpec:
        _obj(d, path, ("id", "kind", "points", "width"))
        return cls(
            id=_str(d["id"], _at(path, "id"), nonempty=True),
            kind=_choice(d["kind"], _at(path, "kind"), PATH_KINDS),
            points=_points(d["points"], _at(path, "points"), 2),
            width=_num(d["width"], _at(path, "width"), positive=True),
        )


@dataclass(frozen=True)
class Scene:
    bounds: Bounds
    ego: EgoSpec
    name: str = ""
    description: str = ""
    obstacles: tuple[Obstacle, ...] = ()
    actors: tuple[ActorSpec, ...] = ()
    paths: tuple[PathSpec, ...] = ()
    metadata: dict = field(default_factory=dict)

    def boundary_walls(self) -> tuple[Obstacle, ...]:
        """The four walls the level generator builds, in its order: top, bottom, right, left.

        Placed outside the bounds. Empty when ``bounds.walls`` is false.
        """
        if not self.bounds.walls:
            return ()
        (x0, y0), (x1, y1) = self.bounds.min, self.bounds.max
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        hw, hh = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        t = WALL_THICKNESS
        walls = (
            ("wall_top", (cx, y1 + t / 2.0), (hw + t, t / 2.0)),
            ("wall_bottom", (cx, y0 - t / 2.0), (hw + t, t / 2.0)),
            ("wall_right", (x1 + t / 2.0, cy), (t / 2.0, hh + t)),
            ("wall_left", (x0 - t / 2.0, cy), (t / 2.0, hh + t)),
        )
        return tuple(
            Obstacle(id=i, shape="box", center=c, half_extents=h, tag="boundary") for i, c, h in walls
        )

    def static_obstacles(self) -> tuple[Obstacle, ...]:
        """Boundary walls first, then the scene's obstacles, as the generator orders them."""
        return self.boundary_walls() + self.obstacles

    def to_dict(self) -> dict:
        return {
            "format": FORMAT,
            "version": VERSION,
            "name": self.name,
            "description": self.description,
            "bounds": self.bounds.to_dict(),
            "obstacles": [o.to_dict() for o in self.obstacles],
            "ego": self.ego.to_dict(),
            "actors": [a.to_dict() for a in self.actors],
            "paths": [p.to_dict() for p in self.paths],
            "metadata": _json(self.metadata, "metadata"),
        }

    @classmethod
    def from_dict(cls, d: Any) -> Scene:
        _obj(
            d,
            "",
            ("format", "version", "bounds", "ego"),
            ("name", "description", "obstacles", "actors", "paths", "metadata"),
        )
        if d["format"] != FORMAT:
            raise SceneError(f"format: expected {FORMAT!r}")
        if isinstance(d["version"], bool) or d["version"] != VERSION:
            raise SceneError(f"version: unsupported, expected {VERSION}")
        metadata = _json(d.get("metadata", {}), "metadata")
        if not isinstance(metadata, dict):
            raise SceneError("metadata: expected an object")
        return cls(
            bounds=Bounds.from_dict(d["bounds"]),
            ego=EgoSpec.from_dict(d["ego"]),
            name=_str(d.get("name", ""), "name"),
            description=_str(d.get("description", ""), "description"),
            obstacles=tuple(
                Obstacle.from_dict(o, _at("obstacles", i))
                for i, o in enumerate(_list(d.get("obstacles", []), "obstacles"))
            ),
            actors=tuple(
                ActorSpec.from_dict(a, _at("actors", i))
                for i, a in enumerate(_list(d.get("actors", []), "actors"))
            ),
            paths=tuple(
                PathSpec.from_dict(p, _at("paths", i))
                for i, p in enumerate(_list(d.get("paths", []), "paths"))
            ),
            metadata=metadata,
        )
