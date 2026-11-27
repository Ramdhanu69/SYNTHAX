"""JSON-safe frames of a live session, and the static scene description a viewer draws.

Every number in a frame is a finite float rounded to 4 decimals (or an int, or None for
"unknown"), so ``json.dumps(frame, allow_nan=False)`` always works.

A frame: ``step``, ``time`` (s), ``done``, ``running``, ``speed``, ``driver``, ``seed``,
``vehicles`` (``id``, ``kind`` ego or actor, ``pose`` [x, y, yaw], ``size`` [half length,
half width], ``active`` false once despawned), ``ego`` (``pose``, ``speed`` m/s,
``yaw_rate`` rad/s, ``action``), ``goal`` (``position``, ``radius``), ``lidar`` (one
segment [x0, y0, x1, y1] per beam, from the ego centre to the hit or the range) and
``hud`` (``speed``, ``goal_distance``, ``time``, ``collided_with``, ``clearance`` (m to the
nearest body now), ``min_clearance`` (smallest so far), ``reward``, ``return``, ``success``,
``steps``, ``level_seed``, plus ``traffic_level`` and ``intent`` for junctions).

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

CLEARANCE_RANGE = 6.0  # m: farther clearances are reported as this
EGO = "ego"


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


def scene_payload(scene: Scene) -> dict[str, Any]:
    """What a viewer needs to draw the static scene: bounds, every solid (walls first), paths."""
    return {
        "name": scene.name,
        "description": scene.description,
        "bounds": scene.bounds.to_dict(),
        "obstacles": [o.to_dict() for o in scene.static_obstacles()],
        "paths": [path.to_dict() for path in scene.paths],
        "ego": {"type": scene.ego.vehicle.type, "goal": scene.ego.goal.to_dict()},
        "actors": [{"id": a.id, "type": a.vehicle.type} for a in scene.actors],
    }


def make_frame(session: Any) -> dict[str, Any]:
    """The frame of a ``SimSession`` now. Reads the world; changes nothing."""
    with session.lock:
        env = session.env
        world, scene, c = env.world, env.scene, env.config
        info = session.info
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
            "seed": session.seed,
            "scene": scene.name,
            "vehicles": vehicles,
            "ego": {"pose": _nums((ego.x, ego.y, ego.yaw)), "speed": num(speed), "yaw_rate": num(yaw_rate), "action": _nums(session.action)},
            "goal": {"position": _nums(scene.ego.goal.position), "radius": num(scene.ego.goal.radius)},
            "lidar": lidar,
            "hud": hud,
        }
