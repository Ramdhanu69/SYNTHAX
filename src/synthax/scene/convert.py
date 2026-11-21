"""Convert between generated ``Level`` objects and scenes.

Imports the engine's level type (and so, through ``synthax.engine``, PyBullet).
"""

from __future__ import annotations

from synthax.engine.geometry import Box, Pose2D
from synthax.engine.levels import Level

from .schema import (
    DEFAULT_HEIGHT,
    Bounds,
    EgoSpec,
    Goal,
    Obstacle,
    Scene,
    SceneError,
    VehicleSpec,
)

GOAL_RADIUS = 0.4  # EnvConfig.goal_radius default; a Level carries no goal radius


def level_to_scene(level: Level) -> Scene:
    """A scene for ``level``. Boundary walls come from ``Scene.boundary_walls``; the
    interior obstacles keep the generator's order."""
    half = level.arena_size / 2.0
    obstacles = tuple(
        Obstacle(
            id=f"o{i}",
            shape="box",
            center=(b.cx, b.cy),
            half_extents=(b.hx, b.hy),
            yaw=0.0,
            height=DEFAULT_HEIGHT,
            tag="obstacle",
        )
        for i, b in enumerate(level.walls[4:], start=1)
    )
    return Scene(
        name=f"level_seed_{level.seed}",
        description=f"Generated level, seed {level.seed}, arena {level.arena_size} m.",
        bounds=Bounds(min=(-half, -half), max=(half, half), walls=True),
        obstacles=obstacles,
        ego=EgoSpec(
            vehicle=VehicleSpec(type="diffdrive"),
            pose=(level.start.x, level.start.y, level.start.yaw),
            goal=Goal(position=level.goal, radius=GOAL_RADIUS),
        ),
        metadata={"level_seed": level.seed},
    )


def scene_to_level(scene: Scene) -> Level:
    """The ``Level`` a scene describes: a centred square arena with walls, axis-aligned
    boxes of the default height, and a diffdrive ego. Actors and paths are not part of a
    level and are ignored. Anything else raises ``SceneError``."""
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    if not scene.bounds.walls:
        raise SceneError("bounds.walls: a level needs boundary walls")
    if not (x0 == y0 == -x1 == -y1):
        raise SceneError("bounds: a level needs a centred square arena")
    if scene.ego.vehicle.type != "diffdrive":
        raise SceneError("ego.vehicle.type: a level needs a diffdrive ego")
    boxes = []
    for i, o in enumerate(scene.obstacles):
        if o.shape != "box" or o.yaw != 0.0 or o.height != DEFAULT_HEIGHT:
            raise SceneError(f"obstacles[{i}]: a level needs axis-aligned boxes of height {DEFAULT_HEIGHT}")
        boxes.append(Box(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1]))  # type: ignore[index]
    walls = tuple(Box(w.center[0], w.center[1], w.half_extents[0], w.half_extents[1]) for w in scene.boundary_walls())  # type: ignore[index]
    seed = scene.metadata.get("level_seed", 0)
    return Level(
        seed=seed if isinstance(seed, int) and not isinstance(seed, bool) else 0,
        arena_size=x1 - x0,
        walls=walls + tuple(boxes),
        start=Pose2D(*scene.ego.pose),
        goal=scene.ego.goal.position,
    )
