"""JSON-safe frames of a live session, and the static scene description a viewer draws.

Every number in a frame is a finite float rounded to 4 decimals (or an int, or None for
"unknown"), so ``json.dumps(frame, allow_nan=False)`` always works.

A frame: ``step``, ``time`` (s), ``done``, ``running``, ``speed``, ``driver``,
``driver_status`` (``drivers.driver_status``, or the model error), ``driver_error`` (the
message of a model that failed, else None), ``seed``,
``vehicles`` (``id``, ``kind`` ego or actor, ``pose`` [x, y, yaw], ``size`` [half length,
half width], ``active`` false once despawned), ``ego`` (``pose``, ``speed`` m/s,
``yaw_rate`` rad/s, ``action``), ``goal`` (``position``, ``radius``), ``lidar`` (one
segment [x0, y0, x1, y1] per beam, from the ego centre to the hit or the range) and
``hud`` (``speed``, ``goal_distance``, ``time``, ``collided_with``, ``clearance`` (m to the
nearest body now), ``min_clearance`` (smallest so far), ``reward``, ``return``, ``success``,
``steps``, ``level_seed``, plus ``traffic_level`` and ``intent`` for junctions).

Extra junction bots (``metadata["extra_bots"]``) carry their ``driver`` name in
``vehicles`` and ``objects``, and ``bots`` lists them: ``id``, ``driver``, ``status`` (plain
words) and ``active``; it is empty for other scenes.

``objects`` are what the ego "detects" (``detect_objects``): every active actor and every
static obstacle that is not map furniture (boundary walls and buildings are drawn as the
map), within ``DETECT_RANGE``, nearest first. Each has ``id``, ``kind`` (``car``,
``pedestrian`` or ``obstacle``), ``position`` and ``velocity`` relative to the ego in the
ego frame (x forward, y left; m and m/s), ``distance``, ``tca`` and ``dca`` (time in s
and distance in m of the closest approach if both keep their velocities, looking at most
``HORIZON`` ahead) and ``risk``: 2 when the closest approach is under ``DANGER`` m within
``DANGER_TIME`` s, 1 under ``CAUTION`` m within ``CAUTION_TIME`` s, else 0. A static
obstacle is located at the point of its footprint nearest the ego.

Clearance has the environment's own meaning when it defines one: a car environment
(junctions) measures it to the traffic only (``CarSceneEnv.clearance``, and its
``min_clearance``). Otherwise it counts every body except the ground (``clearance`` here).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pybullet as p

from synthax.scene.schema import Scene

from .drivers import driver_status

CLEARANCE_RANGE = 6.0  # m: farther clearances are reported as this
EGO = "ego"
DETECT_RANGE = 6.0  # m, the LiDAR range
HORIZON = 5.0  # s of constant-velocity prediction
# Model scale: a car is 0.5 m long, so two car centres 0.5 m apart are about to touch.
DANGER, DANGER_TIME = 0.5, 2.0  # m, s
CAUTION, CAUTION_TIME = 1.0, 4.0  # m, s
MAP_TAGS = ("boundary", "building")


def num(x: Any) -> float | None:
    x = float(x)
    return round(x, 4) if math.isfinite(x) else None


def _nums(xs: Any) -> list[float | None]:
    return [num(x) for x in xs]


def clearance(world: Any) -> float:
    """Closest-points distance (m) from the ego body to any other body except the ground."""
    cid, ego = world.client_id, world.ego.body
    best = CLEARANCE_RANGE
    for i in range(p.getNumBodies(physicsClientId=cid)):
        body = p.getBodyUniqueId(i, physicsClientId=cid)
        name = world.body_name(body)
        if body == ego or name is None or name in world.despawned:
            continue
        for point in p.getClosestPoints(ego, body, CLEARANCE_RANGE, physicsClientId=cid):
            best = min(best, point[8])
    return max(best, 0.0)


def current_clearance(env: Any) -> float:
    """The environment's ``clearance()`` if it has one, else ``clearance(env.world)``."""
    own = getattr(env, "clearance", None)
    return float(own()) if callable(own) else clearance(env.world)


def detect_objects(ego: tuple[float, ...], others: Any) -> list[dict[str, Any]]:
    """Objects relative to the ego. ``ego`` is world ``(x, y, yaw, vx, vy)``; ``others`` are
    world ``(id, kind, x, y, vx, vy)``. Pure: no PyBullet."""
    x, y, yaw, vx, vy = ego
    c, s = math.cos(yaw), math.sin(yaw)
    out = []
    for oid, kind, ox, oy, ovx, ovy in others:
        dx, dy, dvx, dvy = ox - x, oy - y, ovx - vx, ovy - vy
        rx, ry = c * dx + s * dy, -s * dx + c * dy
        rvx, rvy = c * dvx + s * dvy, -s * dvx + c * dvy
        distance = math.hypot(rx, ry)
        if distance > DETECT_RANGE:
            continue
        v2 = rvx * rvx + rvy * rvy
        tca = 0.0 if v2 < 1e-9 else min(HORIZON, max(0.0, -(rx * rvx + ry * rvy) / v2))
        dca = math.hypot(rx + rvx * tca, ry + rvy * tca)
        risk = 2 if dca < DANGER and tca <= DANGER_TIME else 1 if dca < CAUTION and tca <= CAUTION_TIME else 0
        out.append(
            {
                "id": oid,
                "kind": kind,
                "position": _nums((rx, ry)),
                "velocity": _nums((rvx, rvy)),
                "distance": num(distance),
                "tca": num(tca),
                "dca": num(dca),
                "risk": risk,
            }
        )
    out.sort(key=lambda o: o["distance"])
    return out


def nearest_point(o: Any, x: float, y: float) -> tuple[float, float]:
    """The point of an obstacle's footprint nearest (x, y) (the point itself when inside)."""
    cx, cy = o.center
    if o.shape == "cylinder":
        d = math.hypot(x - cx, y - cy)
        k = 0.0 if d <= o.radius else (d - o.radius) / d
        return x - (x - cx) * k, y - (y - cy) * k
    c, s = math.cos(o.yaw), math.sin(o.yaw)
    lx, ly = c * (x - cx) + s * (y - cy), -s * (x - cx) + c * (y - cy)
    hx, hy = o.half_extents
    lx, ly = min(hx, max(-hx, lx)), min(hy, max(-hy, ly))
    return cx + c * lx - s * ly, cy + s * lx + c * ly


def _world_velocity(world: Any, vid: str) -> tuple[float, float]:
    linear, _ = p.getBaseVelocity(world.vehicles[vid].body, physicsClientId=world.client_id)
    return linear[0], linear[1]


def frame_objects(world: Any, scene: Scene) -> list[dict[str, Any]]:
    """``detect_objects`` for the ego of a live world."""
    ego = world.pose(EGO)
    others = []
    for vid, vehicle in world.vehicles.items():
        if vid == EGO or vid in world.despawned:
            continue
        pose = vehicle.pose()
        kind = "pedestrian" if vehicle.type_name == "pedestrian" else "car"
        others.append((vid, kind, pose.x, pose.y, *_world_velocity(world, vid)))
    for o in scene.obstacles:
        if o.tag not in MAP_TAGS:
            others.append((o.id, "obstacle", *nearest_point(o, ego.x, ego.y), 0.0, 0.0))
    return detect_objects((ego.x, ego.y, ego.yaw, *_world_velocity(world, EGO)), others)


def bot_status(actor: Any, world: Any) -> str:
    """An extra bot's doing in plain words: its own ``status`` (``DrivenBot``), else driving or done."""
    if actor.id in world.despawned:
        return "left the junction"
    return getattr(actor, "status", None) or ("stopped" if getattr(actor, "finished", False) else "driving")


def overlays(scene: Scene) -> dict[str, Any]:
    """Static guides for the demo view: ``route`` (the ego's planned polyline: the
    ``ego_route`` path, else the first ``route`` path, else start to goal), ``stop_line``
    (two points) and ``zone`` (the conflict zone, [min, max]) from a junction's metadata or
    None, ``lanes`` (the lane centre polylines) and ``intent`` (or None)."""
    routes = [path for path in scene.paths if path.kind == "route"]
    route = next((path for path in routes if path.id == "ego_route"), routes[0] if routes else None)
    points = route.points if route is not None else (scene.ego.pose[:2], scene.ego.goal.position)
    meta = scene.metadata
    stop_line, zone = meta.get("stop_line"), meta.get("zone")
    return {
        "route": [_nums(pt) for pt in points],
        "stop_line": [_nums(pt) for pt in stop_line] if stop_line else None,
        "zone": [_nums(pt) for pt in zone] if zone else None,
        "lanes": [[_nums(pt) for pt in path.points] for path in scene.paths if path.kind == "lane"],
        "intent": meta.get("intent"),
    }


def scene_payload(scene: Scene) -> dict[str, Any]:
    """What a viewer needs to draw the static scene: bounds, every solid (walls first), paths,
    and the demo view's ``overlays``. A drone scene gives ``name`` and ``drone`` (its plain form)."""
    if not isinstance(scene, Scene):
        from synthax.drone.scenes import to_dict

        return {"name": f"drone {scene.kind}", "drone": to_dict(scene)}
    return {
        "name": scene.name,
        "description": scene.description,
        "bounds": scene.bounds.to_dict(),
        "obstacles": [o.to_dict() for o in scene.static_obstacles()],
        "paths": [path.to_dict() for path in scene.paths],
        "ego": {"type": scene.ego.vehicle.type, "goal": scene.ego.goal.to_dict()},
        "actors": [{"id": a.id, "type": a.vehicle.type} for a in scene.actors],
        "overlays": overlays(scene),
    }


def make_frame(session: Any) -> dict[str, Any]:
    """The frame of a ``SimSession`` now. Reads the world; changes nothing."""
    if getattr(session, "kind", None) == "drone":
        from .drone_session import drone_frame

        return drone_frame(session)
    with session.lock:
        env = session.env
        world, scene, c = env.world, env.scene, env.config
        info = session.info
        extra = scene.metadata.get("extra_bots", {})
        vehicles = []
        for vid, vehicle in world.vehicles.items():
            pose = vehicle.pose()
            vehicles.append(
                {
                    "id": vid,
                    "kind": "ego" if vid == EGO else "actor",
                    "pose": _nums((pose.x, pose.y, pose.yaw)),
                    "size": _nums(vehicle.half_extents[:2]),
                    "active": vid not in world.despawned,
                    **({"driver": extra[vid]} if vid in extra else {}),
                }
            )
        ego = world.pose(EGO)
        speed, yaw_rate = world.velocity(EGO)
        distances, _ = world.raycast(EGO, c.lidar_beams, c.lidar_range)
        headings = ego.yaw + (np.linspace(-math.pi, math.pi, c.lidar_beams) if c.lidar_beams > 1 else np.zeros(1))
        lidar = [
            _nums((ego.x, ego.y, ego.x + d * math.cos(h), ego.y + d * math.sin(h))) for d, h in zip(distances, headings)
        ]
        time = session.steps * session.dt
        hud = {
            "speed": num(speed),
            "goal_distance": num(info["distance_to_goal"]),
            "time": num(time),
            "collided_with": info.get("collided_with"),
            "clearance": num(current_clearance(env)),
            "min_clearance": num(session.min_clearance),
            "reward": num(session.reward),
            "return": num(session.total_reward),
            "success": bool(info.get("success", False)),
            "steps": session.steps,
            "level_seed": int(info.get("level_seed", session.level_seed)),
        }
        for key in ("traffic_level", "intent"):
            if key in info:
                hud[key] = info[key]
        return {
            "step": session.steps,
            "time": num(time),
            "done": session.done,
            "running": session.running,
            "speed": num(session.speed),
            "driver": session.driver_name,
            "driver_status": f"model error: {session.driver_error}" if session.driver_error else driver_status(session.policy, info),
            "driver_error": session.driver_error,
            "seed": session.seed,
            "scene": scene.name,
            "vehicles": vehicles,
            "ego": {"pose": _nums((ego.x, ego.y, ego.yaw)), "speed": num(speed), "yaw_rate": num(yaw_rate), "action": _nums(session.action)},
            "goal": {"position": _nums(scene.ego.goal.position), "radius": num(scene.ego.goal.radius)},
            "lidar": lidar,
            "objects": [{**o, "driver": extra[o["id"]]} if o["id"] in extra else o for o in frame_objects(world, scene)],
            "bots": [
                {"id": a.id, "driver": extra[a.id], "status": bot_status(a, world), "active": a.id not in world.despawned}
                for a in env.actors
                if a.id in extra
            ],
            "hud": hud,
        }
