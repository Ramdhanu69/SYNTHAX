"""Custom maps: a small editor document turned into a validated car scene.

Document (JSON object; lengths in metres, angles in radians, the map spans
``[0, width] x [0, height]``)::

    {"name": "my map",                                  optional
     "size": [width, height],
     "obstacles": [{"kind": "box"|"wall"|"cone", "x", "y", "w", "h", "yaw"}],   optional
     "start": [x, y, yaw],
     "goal": [x, y],
     "route": [[x, y], ...],                            optional waypoints between start and goal
     "bots": [{"start": [x, y, yaw], "route": [[x, y], ...]}]}                  optional

``check_document`` returns every problem as ``{"where": <JSON path>, "message": ...}``:
unknown or missing keys, bad numbers, size caps, too many objects, anything outside the
map, a start or bot overlapping an obstacle or another car, and a goal the car cannot
reach (A* on the occupancy grid, obstacles grown by ``CAR_CLEARANCE``). ``build_scene``
raises ``CustomError`` with that list, or returns the scene, checked again by
``validate_scene``. The ego is a car with the route ``ego_route`` = start, waypoints,
goal; each bot is a car actor driving start, its waypoints at ``BOT_SPEED``, then stopping.
"""

from __future__ import annotations

import math
from typing import Any

from .io import validate_scene
from .schema import ActorSpec, Behavior, Bounds, EgoSpec, Goal, Obstacle, PathSpec, Scene, SceneError, VehicleSpec

MIN_SIZE, MAX_SIZE = 4.0, 30.0  # m, each side of the map
MIN_PART, MAX_PART = 0.05, 20.0  # m, obstacle width and height
MAX_OBSTACLES = 60
MAX_ROUTE = 50  # waypoints per route
MAX_BOTS = 4
MAX_NAME = 64  # characters
MAX_WHERE = 80  # characters of an error's `where` (it can hold a key the sender chose)
KINDS = {"box": 0.5, "wall": 0.6, "cone": 0.3}  # obstacle kind -> height (m)
CAR_RADIUS = math.hypot(0.25, 0.12)  # m: the car's circumscribed radius
CAR_CLEARANCE = 0.2  # m: obstacles grow by this for the reachability check (car half width plus margin)
GOAL_RADIUS = 0.4  # m
BOT_SPEED = 0.6  # m/s
BOT_GAP = 0.3  # m kept to a car ahead on the bot's route

_KEYS = {"size", "start", "goal"}
_OPTIONAL = {"name", "obstacles", "route", "bots"}
_OBSTACLE_KEYS = {"kind", "x", "y", "w", "h", "yaw"}
_BOT_KEYS = {"start", "route"}


class CustomError(ValueError):
    """A document that cannot become a scene; ``errors`` lists every problem with its place."""

    def __init__(self, errors: list[dict[str, str]]) -> None:
        super().__init__("; ".join(f"{e['where']}: {e['message']}" for e in errors))
        self.errors = errors


class _Problems:
    def __init__(self) -> None:
        self.errors: list[dict[str, str]] = []

    def add(self, where: str, message: str) -> None:
        # `where` can hold a key the sender made up; a long one must not come back whole.
        self.errors.append({"where": where if len(where) <= MAX_WHERE else where[: MAX_WHERE - 1] + "…", "message": message})

    def keys(self, d: Any, where: str, required: set[str], optional: frozenset[str] = frozenset()) -> bool:
        if not isinstance(d, dict):
            self.add(where or "document", "expected an object")
            return False
        for key in sorted(set(d) - required - optional):
            self.add(_at(where, key), "unknown key")
        missing = sorted(required - set(d))
        for key in missing:
            self.add(_at(where, key), "missing")
        return not missing

    def number(self, v: Any, where: str) -> float | None:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            self.add(where, "expected a finite number")
            return None
        return float(v)

    def vector(self, v: Any, where: str, n: int) -> tuple[float, ...] | None:
        if not isinstance(v, list) or len(v) != n:
            self.add(where, f"expected a list of {n} numbers")
            return None
        values = [self.number(x, f"{where}[{i}]") for i, x in enumerate(v)]
        return None if None in values else tuple(values)  # type: ignore[arg-type]

    def points(self, v: Any, where: str, maximum: int) -> list[tuple[float, float]] | None:
        if not isinstance(v, list):
            self.add(where, "expected a list of [x, y] points")
            return None
        if len(v) > maximum:
            self.add(where, f"too many points: {len(v)}, at most {maximum}")
            return None
        out = [self.vector(p, f"{where}[{i}]", 2) for i, p in enumerate(v)]
        return None if None in out else out  # type: ignore[return-value]


def _at(where: str, key: str | int) -> str:
    if isinstance(key, int):
        return f"{where}[{key}]"
    return f"{where}.{key}" if where else key


def _box(o: dict[str, Any]) -> Obstacle:
    return Obstacle(
        id="", shape="box", center=(o["x"], o["y"]), half_extents=(o["w"] / 2.0, o["h"] / 2.0), yaw=o["yaw"]
    )


def _corners(box: Obstacle) -> list[tuple[float, float]]:
    c, s = math.cos(box.yaw), math.sin(box.yaw)
    hx, hy = box.half_extents  # type: ignore[misc]
    return [(box.center[0] + c * a - s * b, box.center[1] + s * a + c * b) for a in (-hx, hx) for b in (-hy, hy)]


def _gap(box: Obstacle, x: float, y: float) -> float:
    """Distance (m) from a point to a box; 0 inside it."""
    c, s = math.cos(box.yaw), math.sin(box.yaw)
    dx, dy = x - box.center[0], y - box.center[1]
    hx, hy = box.half_extents  # type: ignore[misc]
    return math.hypot(max(abs(c * dx + s * dy) - hx, 0.0), max(abs(-s * dx + c * dy) - hy, 0.0))


def _parse(doc: Any, problems: _Problems) -> dict[str, Any]:
    """The document's values; any problem with its shape or numbers goes to ``problems``."""
    out: dict[str, Any] = {"name": "", "obstacles": [], "route": [], "bots": []}
    if not problems.keys(doc, "", _KEYS, frozenset(_OPTIONAL)):
        return out
    if "name" in doc:
        if not isinstance(doc["name"], str) or len(doc["name"]) > MAX_NAME:
            problems.add("name", f"expected text of at most {MAX_NAME} characters")
        else:
            out["name"] = doc["name"]
    out["size"] = problems.vector(doc["size"], "size", 2)
    for i, side in enumerate(out["size"] or ()):
        if not MIN_SIZE <= side <= MAX_SIZE:
            problems.add(f"size[{i}]", f"must be between {MIN_SIZE:g} and {MAX_SIZE:g} m")
    out["start"] = problems.vector(doc["start"], "start", 3)
    out["goal"] = problems.vector(doc["goal"], "goal", 2)
    out["route"] = problems.points(doc.get("route", []), "route", MAX_ROUTE)

    obstacles = doc.get("obstacles", [])
    if not isinstance(obstacles, list):
        problems.add("obstacles", "expected a list")
    elif len(obstacles) > MAX_OBSTACLES:
        problems.add("obstacles", f"too many objects: {len(obstacles)}, at most {MAX_OBSTACLES}")
    else:
        for i, o in enumerate(obstacles):
            where = _at("obstacles", i)
            if not problems.keys(o, where, _OBSTACLE_KEYS):
                continue
            if o["kind"] not in KINDS:
                problems.add(_at(where, "kind"), f"expected one of {', '.join(KINDS)}")
            values = {k: problems.number(o[k], _at(where, k)) for k in ("x", "y", "w", "h", "yaw")}
            for k in ("w", "h"):
                if values[k] is not None and not MIN_PART <= values[k] <= MAX_PART:  # type: ignore[operator]
                    problems.add(_at(where, k), f"must be between {MIN_PART:g} and {MAX_PART:g} m")
            out["obstacles"].append({"kind": o["kind"], **values})

    bots = doc.get("bots", [])
    if not isinstance(bots, list):
        problems.add("bots", "expected a list")
    elif len(bots) > MAX_BOTS:
        problems.add("bots", f"too many bots: {len(bots)}, at most {MAX_BOTS}")
    else:
        for i, b in enumerate(bots):
            where = _at("bots", i)
            if not problems.keys(b, where, _BOT_KEYS):
                continue
            start = problems.vector(b["start"], _at(where, "start"), 3)
            route = problems.points(b["route"], _at(where, "route"), MAX_ROUTE)
            if route == []:
                problems.add(_at(where, "route"), "needs at least one point")
            out["bots"].append({"start": start, "route": route})
    return out


def _check_places(d: dict[str, Any], problems: _Problems) -> list[Obstacle]:
    """Map and overlap rules for parsed values without problems; returns the obstacles as boxes."""
    width, height = d["size"]

    def inside(xy: tuple[float, ...], where: str) -> bool:
        if 0.0 <= xy[0] <= width and 0.0 <= xy[1] <= height:
            return True
        problems.add(where, "outside the map")
        return False

    boxes = [_box(o) for o in d["obstacles"]]
    for i, box in enumerate(boxes):
        if any(not (-1e-9 <= x <= width + 1e-9 and -1e-9 <= y <= height + 1e-9) for x, y in _corners(box)):
            problems.add(_at("obstacles", i), "outside the map")

    def clear(xy: tuple[float, ...], where: str, radius: float, what: str) -> None:
        for j, box in enumerate(boxes):
            if _gap(box, xy[0], xy[1]) <= radius:
                problems.add(where, f"{what} obstacles[{j}]")
                return

    cars: list[tuple[str, tuple[float, ...]]] = []
    if inside(d["start"], "start"):
        clear(d["start"], "start", CAR_RADIUS, "the car overlaps")
        cars.append(("start", d["start"]))
    if inside(d["goal"], "goal"):
        clear(d["goal"], "goal", 0.0, "inside")
    for j, point in enumerate(d["route"]):
        if inside(point, f"route[{j}]"):
            clear(point, f"route[{j}]", 0.0, "inside")
    for i, bot in enumerate(d["bots"]):
        where = _at(_at("bots", i), "start")
        if inside(bot["start"], where):
            clear(bot["start"], where, CAR_RADIUS, "the bot overlaps")
            for other, xy in cars:
                if math.dist(xy[:2], bot["start"][:2]) <= 2.0 * CAR_RADIUS:
                    problems.add(where, f"overlapping the car at {other}")
                    break
            cars.append((where, bot["start"]))
        for j, point in enumerate(bot["route"]):
            at = _at(_at(_at("bots", i), "route"), j)
            if inside(point, at):
                clear(point, at, 0.0, "inside")
    return boxes


def _scene(d: dict[str, Any], boxes: list[Obstacle]) -> Scene:
    width, height = d["size"]
    sx, sy, syaw = d["start"]
    obstacles = tuple(
        Obstacle(
            id=f"{o['kind']}_{i}",
            shape="box",
            center=box.center,
            half_extents=box.half_extents,
            yaw=box.yaw,
            height=KINDS[o["kind"]],
            tag=o["kind"],
        )
        for i, (o, box) in enumerate(zip(d["obstacles"], boxes))
    )
    actors = tuple(
        ActorSpec(
            id=f"bot_{i}",
            vehicle=VehicleSpec("car"),
            pose=bot["start"],
            behavior=Behavior(
                type="waypoints", points=(bot["start"][:2], *bot["route"]), speed=BOT_SPEED, follow_gap=BOT_GAP
            ),
        )
        for i, bot in enumerate(d["bots"])
    )
    return Scene(
        name=f"custom: {d['name']}" if d["name"] else "custom",
        description="A custom map from the editor.",
        bounds=Bounds(min=(0.0, 0.0), max=(width, height), walls=True),
        obstacles=obstacles,
        ego=EgoSpec(VehicleSpec("car"), (sx, sy, syaw), Goal(d["goal"], GOAL_RADIUS)),
        actors=actors,
        paths=(PathSpec(id="ego_route", kind="route", points=((sx, sy), *d["route"], d["goal"]), width=0.5),),
    )


def _checked(doc: Any) -> tuple[Scene | None, list[dict[str, str]]]:
    problems = _Problems()
    d = _parse(doc, problems)
    if problems.errors:
        return None, problems.errors
    boxes = _check_places(d, problems)
    if problems.errors:
        return None, problems.errors
    scene = _scene(d, boxes)
    try:
        validate_scene(scene)
    except SceneError as e:
        return None, [{"where": "scene", "message": str(e)}]
    from .raster import plan_route  # imports the engine (PyBullet); only needed for this check

    if plan_route(scene, d["start"][:2], d["goal"], inflation=CAR_CLEARANCE) is None:
        return None, [{"where": "goal", "message": "unreachable: no way from the start to the goal past the obstacles"}]
    return scene, []


def check_document(doc: Any) -> list[dict[str, str]]:
    """Every problem of an editor document (see the module docstring); empty when it is valid."""
    return _checked(doc)[1]


def build_scene(doc: Any) -> Scene:
    """The scene of a valid editor document; raises ``CustomError`` listing every problem."""
    scene, errors = _checked(doc)
    if errors:
        raise CustomError(errors)
    return scene  # type: ignore[return-value]
