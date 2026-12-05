"""A seeded four-way road junction with an ego car and traffic bots (pure data).

Model scale: a 10 x 10 m arena with toy-sized cars, so the engine's constants
(240 Hz physics, 30 Hz control, 6 m LiDAR) stay valid. The junction centre is the
origin; the four arms run along the axes. Each road has one lane per direction
(``lane_width``) and a ``sidewalk`` strip on each side; the four corner blocks
(the buildings) fill the rest of each quadrant. The ``conflict zone`` is the square
between the building corners, ``|x|, |y| <= lane_width + sidewalk``.

The layout is built for left-hand traffic (India) and mirrored in x for
``drive_side="right"`` (east and west swap, so do left and right turns), so the same
seed gives the mirror image of the same scenario.

The ego starts on the south arm heading north with an intent drawn from the seed
(straight, left or right); its route is the path ``ego_route`` (kind ``route``) and its
goal is the end of the exit arm. Bots enter from the other three arms, drive a
waypoint route (straight or turning) to the end of an exit arm and despawn there.
``metadata`` holds the junction geometry, the intent and each bot's arms and turn.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from ..schema import ActorSpec, Behavior, Bounds, EgoSpec, Goal, Obstacle, PathSpec, Scene, VehicleSpec

HALF = 5.0  # m, half the arena side
EGO_START = 4.0  # m from the centre, on the south arm
GOAL_DISTANCE = 4.0  # m from the centre, on the exit arm
GOAL_RADIUS = 0.4  # m
BOT_EXIT = 4.7  # m from the centre: a bot's last waypoint
LANE_END = 4.85  # m from the centre: the far end of the lane paths
TURN_RADIUS = 0.7  # m, every turn; the car's smallest radius is 0.52 m
ARC_POINTS = 10  # segments per 90 degree arc
BOT_SLOTS = (2.6, 3.5, 4.4)  # m from the centre: spawn places on an arm, front first
SLOT_JITTER = 0.1  # m
BOT_SPEED = (0.5, 0.9)  # m/s before the level's speed factor
INTENTS = ("straight", "left", "right")
ARMS = {"east": (1.0, 0.0), "north": (0.0, 1.0), "west": (-1.0, 0.0), "south": (0.0, -1.0)}
BOT_ARMS = ("east", "north", "west")  # the ego owns the south arm's inbound lane

# traffic level -> (min bots, max bots, speed factor, follow gap in m, latest start in s)
LEVELS = {
    0: (0, 0, 1.0, 0.5, 15.0),
    1: (1, 2, 1.0, 0.5, 15.0),
    2: (3, 4, 1.0, 0.5, 15.0),
    3: (5, 6, 1.3, 0.35, 10.0),
}

_MIRROR_ARM = {"east": "west", "west": "east", "north": "north", "south": "south"}
_MIRROR_TURN = {"straight": "straight", "left": "right", "right": "left"}
_BLOCKS = (("block_ne", 1.0, 1.0), ("block_nw", -1.0, 1.0), ("block_sw", -1.0, -1.0), ("block_se", 1.0, -1.0))


@dataclass(frozen=True)
class JunctionConfig:
    lane_width: float = 0.55  # m
    sidewalk: float = 0.25  # m between the road edge and a building
    drive_side: str = "left"  # "left" (India) or "right"

    def __post_init__(self) -> None:
        if self.drive_side not in ("left", "right"):
            raise ValueError("drive_side must be 'left' or 'right'")
        if self.lane_width <= 0.0 or self.sidewalk < 0.0:
            raise ValueError("lane_width must be positive and sidewalk non-negative")
        if self.lane_width + self.sidewalk + TURN_RADIUS >= EGO_START:
            raise ValueError("the junction is too wide for the arena")


def _left(d: tuple[float, float]) -> tuple[float, float]:
    return -d[1], d[0]


def _turn(d_in: tuple[float, float], d_out: tuple[float, float]) -> str:
    cross = d_in[0] * d_out[1] - d_in[1] * d_out[0]
    return "straight" if abs(cross) < 1e-9 else ("left" if cross > 0 else "right")


def _exit_arm(entry: str, intent: str) -> str:
    u = ARMS[entry]
    d_in = (-u[0], -u[1])
    d_out = {"straight": d_in, "left": _left(d_in), "right": (-_left(d_in)[0], -_left(d_in)[1])}[intent]
    return next(name for name, v in ARMS.items() if v == d_out)


def _lane_point(arm: str, r: float, inbound: bool, w: float) -> tuple[float, float]:
    """The lane centre at distance ``r`` from the centre on an arm (left-hand traffic)."""
    u = ARMS[arm]
    d = (-u[0], -u[1]) if inbound else u
    lx, ly = _left(d)
    return r * u[0] + w / 2.0 * lx, r * u[1] + w / 2.0 * ly


def _route(entry: str, exit_: str, r_start: float, r_end: float, w: float) -> list[tuple[float, float]]:
    """Lane centre from ``r_start`` on the entry arm to ``r_end`` on the exit arm.

    A turn is a 90 degree arc of ``TURN_RADIUS`` tangent to both lane centre lines.
    """
    start = _lane_point(entry, r_start, True, w)
    end = _lane_point(exit_, r_end, False, w)
    u = ARMS[entry]
    d_in, d_out = (-u[0], -u[1]), ARMS[exit_]
    turn = _turn(d_in, d_out)
    if turn == "straight":
        return [start, end]
    # Intersection of the two lane centre lines (they are perpendicular).
    q1 = _left(d_in)
    q2 = _left(d_out)
    k = w / 2.0 * (q2[0] * d_in[0] + q2[1] * d_in[1])
    px, py = w / 2.0 * q1[0] + k * d_in[0], w / 2.0 * q1[1] + k * d_in[1]
    r = TURN_RADIUS
    t1 = (px - r * d_in[0], py - r * d_in[1])
    side = 1.0 if turn == "left" else -1.0
    cx, cy = t1[0] + side * r * q1[0], t1[1] + side * r * q1[1]
    a0 = math.atan2(t1[1] - cy, t1[0] - cx)
    arc = [
        (cx + r * math.cos(a0 + side * math.pi / 2.0 * i / ARC_POINTS), cy + r * math.sin(a0 + side * math.pi / 2.0 * i / ARC_POINTS))
        for i in range(ARC_POINTS + 1)
    ]
    return [start] + arc + [end]


def _heading(arm: str) -> float:
    u = ARMS[arm]
    return math.atan2(-u[1], -u[0])


def generate_junction(seed: int, traffic_level: int = 0, config: JunctionConfig | None = None) -> Scene:
    """The junction scene of ``seed`` at ``traffic_level`` (0 none, 1 light, 2 normal, 3 dense and fast).

    The intent depends on ``seed`` only; the traffic on ``seed`` and ``traffic_level``.
    """
    if traffic_level not in LEVELS:
        raise ValueError(f"traffic_level must be one of {sorted(LEVELS)}")
    cfg = config or JunctionConfig()
    w = cfg.lane_width
    zone = w + cfg.sidewalk
    mirror = cfg.drive_side == "right"

    def pt(xy: tuple[float, float]) -> tuple[float, float]:
        return (round(-xy[0] if mirror else xy[0], 6), round(xy[1], 6))

    def yaw(a: float) -> float:
        return round(math.atan2(math.sin(a), -math.cos(a)) if mirror else a, 6)

    def arm(name: str) -> str:
        return _MIRROR_ARM[name] if mirror else name

    def turn(name: str) -> str:
        return _MIRROR_TURN[name] if mirror else name

    # Corner blocks. Mirroring maps the block set onto itself; ids follow the mirror.
    half = (HALF - zone) / 2.0
    blocks = tuple(
        Obstacle(id=name, shape="box", center=(sx * (zone + half), sy * (zone + half)), half_extents=(half, half), tag="building")
        for name, sx, sy in _BLOCKS
    )

    lanes = []
    for name in ARMS:
        for inbound in (True, False):
            a, b = _lane_point(name, LANE_END, inbound, w), _lane_point(name, zone, inbound, w)
            points = (a, b) if inbound else (b, a)
            lanes.append(PathSpec(id=f"lane_{arm(name)}_{'in' if inbound else 'out'}", kind="lane", points=tuple(pt(p) for p in points), width=w))

    intent = INTENTS[int(np.random.default_rng(seed).integers(len(INTENTS)))]
    ego_exit = _exit_arm("south", intent)
    ego_route = _route("south", ego_exit, EGO_START, GOAL_DISTANCE, w)
    ego = EgoSpec(
        vehicle=VehicleSpec("car"),
        pose=(*pt(ego_route[0]), yaw(_heading("south"))),
        goal=Goal(position=pt(ego_route[-1]), radius=GOAL_RADIUS),
    )
    route = PathSpec(id="ego_route", kind="route", points=tuple(pt(p) for p in ego_route), width=w)

    actors, bots_meta = _bots(seed, traffic_level, w, pt, yaw, arm, turn)
    # Across the ego's lane where it meets the conflict zone.
    lane_x = _lane_point("south", zone, True, w)[0]
    stop_line = ((lane_x - w / 2.0, -zone), (lane_x + w / 2.0, -zone))
    metadata = {
        "scenario": "junction",
        "seed": seed,
        "traffic_level": traffic_level,
        "drive_side": cfg.drive_side,
        "intent": turn(intent),
        "lane_width": w,
        "sidewalk": cfg.sidewalk,
        "zone": [[-zone, -zone], [zone, zone]],
        "stop_line": [list(pt(p)) for p in stop_line],
        "bots": bots_meta,
    }
    return Scene(
        bounds=Bounds(min=(-HALF, -HALF), max=(HALF, HALF), walls=True),
        ego=ego,
        name=f"junction_{seed}_level{traffic_level}",
        description=f"Four-way junction, {cfg.drive_side}-hand traffic, ego intent {turn(intent)}, traffic level {traffic_level}.",
        obstacles=blocks,
        actors=tuple(actors),
        paths=tuple(lanes) + (route,),
        metadata=metadata,
    )


def _bots(seed, level, w, pt, yaw, arm, turn):  # type: ignore[no-untyped-def]
    lo, hi, speed_factor, follow_gap, latest = LEVELS[level]
    rng = np.random.default_rng([seed, level])
    n = int(rng.integers(lo, hi + 1))
    queued: dict[str, list[dict]] = {a: [] for a in BOT_ARMS}
    drawn = []
    for i in range(n):
        free = [a for a in BOT_ARMS if len(queued[a]) < len(BOT_SLOTS)]
        entry = free[int(rng.integers(len(free)))]
        exits = [a for a in ARMS if a != entry]
        bot = {
            "id": f"bot{i + 1}",
            "entry": entry,
            "exit": exits[int(rng.integers(len(exits)))],
            "r": BOT_SLOTS[len(queued[entry])] + float(rng.uniform(-SLOT_JITTER, SLOT_JITTER)),
            "speed": float(rng.uniform(*BOT_SPEED)) * speed_factor,
            "delay": float(rng.uniform(0.0, latest)),
        }
        queued[entry].append(bot)
        drawn.append(bot)
    # On each arm the front bot starts first, so no bot waits behind a parked one.
    for queue in queued.values():
        for bot, delay in zip(queue, sorted(b["delay"] for b in queue)):
            bot["delay"] = delay

    actors, meta = [], {}
    for bot in drawn:
        points = _route(bot["entry"], bot["exit"], bot["r"], BOT_EXIT, w)
        u = ARMS[bot["entry"]]
        bot_turn = _turn((-u[0], -u[1]), ARMS[bot["exit"]])
        actors.append(
            ActorSpec(
                id=bot["id"],
                vehicle=VehicleSpec("car"),
                pose=(*pt(points[0]), yaw(_heading(bot["entry"]))),
                behavior=Behavior(
                    type="waypoints",
                    points=tuple(pt(p) for p in points),
                    speed=round(bot["speed"], 6),
                    start_delay=round(bot["delay"], 6),
                    follow_gap=follow_gap,
                    on_finish="despawn",
                ),
            )
        )
        meta[bot["id"]] = {"from": arm(bot["entry"]), "to": arm(bot["exit"]), "turn": turn(bot_turn)}
    return actors, meta


MAX_EXTRA_BOTS = 4
EXTRA_SPEED = 0.7  # m/s, the route speed of an extra bot
EXTRA_STREAM = 1  # third seed word of the extra bots' exits; the generator's own bots use [seed, level]


def add_extra_bots(scene: Scene, drivers: tuple[str, ...] | list[str]) -> Scene:
    """The junction ``scene`` with one extra bot per driver name (at most ``MAX_EXTRA_BOTS``).

    Extra bots are actors ``extra1``, ``extra2``, ... that enter from the bot arms. Each takes
    the free start slot behind the arm's own bots (``BOT_SLOTS``), on the arm with the most
    free slots (ties in ``BOT_ARMS`` order), so it never overlaps the traffic; its exit arm
    comes from ``default_rng([seed, traffic_level, EXTRA_STREAM])``. Its behaviour is a
    ``waypoints`` route at ``EXTRA_SPEED`` that starts at once; ``metadata["bots"]`` lists it
    like the other bots (so the junction rule sees it) and ``metadata["extra_bots"]`` maps its
    id to its driver name, which the simulator reads. No drivers: the scene itself.
    """
    drivers = tuple(drivers)
    if not drivers:
        return scene
    if len(drivers) > MAX_EXTRA_BOTS:
        raise ValueError(f"at most {MAX_EXTRA_BOTS} extra bots, got {len(drivers)}")
    if any(not isinstance(d, str) or not d for d in drivers):
        raise ValueError("extra bot drivers must be non-empty names")
    meta = scene.metadata
    if meta.get("scenario") != "junction" or "extra_bots" in meta:
        raise ValueError("extra bots go on a generated junction without extra bots")
    w, level, mirror = meta["lane_width"], meta["traffic_level"], meta["drive_side"] == "right"

    def pt(xy: tuple[float, float]) -> tuple[float, float]:
        return (round(-xy[0] if mirror else xy[0], 6), round(xy[1], 6))

    def yaw(a: float) -> float:
        return round(math.atan2(math.sin(a), -math.cos(a)) if mirror else a, 6)

    def arm(name: str) -> str:  # its own inverse
        return _MIRROR_ARM[name] if mirror else name

    used = {a: 0 for a in BOT_ARMS}
    for bot in meta["bots"].values():
        used[arm(bot["from"])] += 1
    rng = np.random.default_rng([meta["seed"], level, EXTRA_STREAM])
    follow_gap = LEVELS[level][3]
    actors, bots, extra = list(scene.actors), dict(meta["bots"]), {}
    for i, driver in enumerate(drivers):
        entry = max(BOT_ARMS, key=lambda a: len(BOT_SLOTS) - used[a])  # max keeps the first of equals
        if used[entry] >= len(BOT_SLOTS):
            raise ValueError(f"no free start slot for extra bot {i + 1} at traffic level {level}")
        exits = [a for a in ARMS if a != entry]
        exit_ = exits[int(rng.integers(len(exits)))]
        points = _route(entry, exit_, BOT_SLOTS[used[entry]], BOT_EXIT, w)
        used[entry] += 1
        vid = f"extra{i + 1}"
        u = ARMS[entry]
        bot_turn = _turn((-u[0], -u[1]), ARMS[exit_])
        actors.append(
            ActorSpec(
                id=vid,
                vehicle=VehicleSpec("car"),
                pose=(*pt(points[0]), yaw(_heading(entry))),
                behavior=Behavior(
                    type="waypoints",
                    points=tuple(pt(p) for p in points),
                    speed=EXTRA_SPEED,
                    follow_gap=follow_gap,
                    on_finish="despawn",
                ),
            )
        )
        bots[vid] = {"from": arm(entry), "to": arm(exit_), "turn": _MIRROR_TURN[bot_turn] if mirror else bot_turn}
        extra[vid] = driver
    return replace(scene, actors=tuple(actors), metadata={**meta, "bots": bots, "extra_bots": extra})
