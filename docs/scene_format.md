# Scene format, version 1

A scene is a JSON file that describes one arena: bounds, static obstacles, the ego vehicle with
its goal, other vehicles (actors) and informational paths. The code is in `src/synthax/scene/`
(pure data, no physics). Check a file with `python -m synthax.scene validate FILE`.

## Conventions

- Units: metres and radians. Planar: x to the right, y up, yaw counter-clockwise from +x.
- Obstacles have a `height` but no z position; they stand on the ground.
- Numbers must be finite. Integers and floats are the same number (`1` and `1.0`); the parsed
  scene holds floats, except inside `metadata` and `vehicle.params`, which keep what was written.
- Strict: an unknown key anywhere is an error, and every error names its JSON path, for example
  `obstacles[2].half_extents[1]: must be positive`. A file with a duplicated key, a `NaN` or
  `Infinity` literal, or invalid JSON is rejected.

## Top level

| Key | Type | Required | Notes |
| --- | --- | --- | --- |
| `format` | string | yes | exactly `"synthax-scene"` |
| `version` | integer | yes | exactly `1` |
| `name`, `description` | string | no | default `""` |
| `bounds` | object | yes | see below |
| `obstacles` | list | no | default `[]` |
| `ego` | object | yes | |
| `actors` | list | no | default `[]` |
| `paths` | list | no | default `[]` |
| `metadata` | object | no | free-form JSON, default `{}` |

`bounds`: `{"min": [x, y], "max": [x, y], "walls": bool}`, all three required, `max` greater than
`min` on both axes. With `walls` true, four boundary walls of thickness 0.3 are added **outside**
the bounds, exactly as the level generator builds them, in this order: top, bottom, right, left
(`Scene.boundary_walls()`; ids `wall_top`, `wall_bottom`, `wall_right`, `wall_left`, tag
`boundary`, height 0.5). They are not stored in `obstacles`. `Scene.static_obstacles()` returns
the walls followed by `obstacles`, which is the order physics bodies are created in.

## Obstacles

| Key | Box | Cylinder |
| --- | --- | --- |
| `id` | required, non-empty string | same |
| `shape` | `"box"` | `"cylinder"` |
| `center` | required `[x, y]` | same |
| `half_extents` | required `[hx, hy]`, both positive | not allowed |
| `radius` | not allowed | required, positive |
| `yaw` | optional, default 0 | not allowed |
| `height` | optional, positive, default 0.5 | same |
| `tag` | optional string, default `""` | same |

## Ego and actors

`ego`: `vehicle`, `pose` `[x, y, yaw]`, `goal` (`position` `[x, y]`, `radius` positive); all required.

`vehicle`: `type` (required) is one of `diffdrive`, `car`, `pedestrian`, `drone`; `params` is a
free-form object (default `{}`). Only `diffdrive` is simulated so far; the others are known
names that the simulator reports as not implemented yet.

Each actor: `id`, `vehicle`, `pose`, `behavior`, all required. `behavior.type` is one of the
following, and each type accepts only its own keys (the written form always lists all of them):

| Type | Required keys | Optional keys (default) |
| --- | --- | --- |
| `stationary` | none | none |
| `constant_velocity` | `speed` | `start_delay` (0) |
| `waypoints` | `points` (at least one `[x, y]`), `speed` | `loop` (false), `on_finish` (`"stop"` or `"despawn"`, default `"stop"`), `start_delay` (0), `follow_gap` (0) |
| `policy` | `name` (non-empty string) | none |

`speed`, `start_delay` and `follow_gap` must not be negative.

What the behaviours do in the simulator (details in `docs/scene_platform.md`, "Actors"):

- `stationary` holds its pose.
- `constant_velocity` waits `start_delay` seconds, then drives straight ahead at `speed` m/s.
- `waypoints` waits `start_delay` seconds, then follows `points` in order at up to `speed` m/s (a
  point counts as reached within 0.15 m). After the last point it starts over if `loop` is true,
  otherwise it stops there (`"stop"`) or leaves the scene (`"despawn"`: it is moved far outside the
  bounds, cannot be touched and is out of LiDAR range). `follow_gap` (m, 0 = off) is the smallest gap
  it keeps between its front and any body ahead; it slows down and stops to keep it.
- `policy` is driven by the function registered under `name` with
  `synthax.sim.actors.register_policy`; a name that is not registered is an error at reset.

Collisions: the ego touching a boundary wall or any obstacle ends the episode with
`info["collided_with"] == "wall"`; touching an actor ends it with that actor's `id`. Contacts of
actors with obstacles, walls or each other only count in `info["actor_collisions"]`.

## Paths

`{"id", "kind", "points", "width"}`, all required: `kind` is one of the path kinds below, `points` has
at least two `[x, y]` points, `width` is positive. A path is information (a lane for a bot to follow
or for a viewer to draw); it is not an obstacle.

| Kind | Meaning |
| --- | --- |
| `lane` | A lane centre line: where traffic drives. |
| `route` | A route to follow, for example the ego's intended path through a junction (`ego_route` in `docs/junction.md`, where the junction generator uses it). It is information like a `lane`, and the simulator does not enforce it. |

The list of kinds is `PATH_KINDS` in `src/synthax/scene/schema.py` (`"lane"`, `"route"`); any other
value is an error.

## Trace files

A run of a scene can be saved as a trace (`synthax.sim.trace`), a separate JSON file that refers to
the scene by name: `{"scene": name, "dt": seconds per frame, "frames": [...]}`, one frame per control
step from the reset on, each `{"step": k, "poses": {"ego": [x, y, yaw], <actor id>: [x, y, yaw]},
"events": [...]}` with the events `{"type": "collision", "with": "wall" or an actor id}`,
`{"type": "goal"}` and `{"type": "actor_collision", "count": n}`. See `docs/scene_platform.md`,
"Trace format".

## Rules across objects

1. `id` values are unique across obstacles, actors and paths.
2. The ego pose, the ego goal position and every actor pose lie inside the bounds (edges count as
   inside) and not inside any obstacle, boundary walls included.
3. Waypoint points and path points lie inside the bounds.

## Canonical form and hash

`dump_scene` writes sorted keys, compact separators (`,` and `:`), UTF-8, no trailing newline, no
NaN. `scene_hash` is the SHA-256 of those bytes, so a scene has one byte form and one hash,
whatever the order of keys or the integer or float spelling in the source file. The three files in
`scenes/` are stored in this form and their hashes are in `tests/scene_hashes.json`.

## Converting levels

`synthax.scene.convert.level_to_scene(level)` gives a centred square scene with walls, ids `o1`,
`o2`, ... in generator order, a diffdrive ego and goal radius 0.4, and `metadata.level_seed`.
`scene_to_level(scene)` goes back, and only for such scenes (centred square bounds with walls,
axis-aligned boxes of height 0.5, a diffdrive ego); anything else raises `SceneError`. Actors and
paths are not part of a level and are ignored.

## Adding a field in a later version

1. Bump `VERSION`, because readers reject unknown keys: a file that uses the new key must not
   pass as version 1. Keep version 1 files loadable by making the new key optional with a default.
2. Add the field to its dataclass in `schema.py`, to `to_dict` (always written) and to `from_dict`
   (optional, with the default) using the helpers there, so errors keep naming the path.
3. Add a rule to `io._check_relations` only if it relates objects to each other.
4. Add an invalid case to `tests/test_scene_io.py` and re-record `tests/scene_hashes.json` for the
   scenes whose canonical bytes changed (a deliberate step, never a side effect).
5. Update this document.

## Worked example

`scenes/corridor.json`, shown indented (the file itself is compact):

```json
{
  "format": "synthax-scene", "version": 1, "name": "corridor",
  "description": "A 10 m by 3 m corridor with two staggered blocks the ego must weave around.",
  "bounds": {"min": [-5.0, -1.5], "max": [5.0, 1.5], "walls": true},
  "obstacles": [
    {"id": "o1", "shape": "box", "center": [-1.5, 0.7], "half_extents": [0.3, 0.6], "yaw": 0.0, "height": 0.5, "tag": "wall"},
    {"id": "o2", "shape": "box", "center": [1.0, -0.7], "half_extents": [0.3, 0.6], "yaw": 0.0, "height": 0.5, "tag": "wall"}
  ],
  "ego": {
    "vehicle": {"type": "diffdrive", "params": {}},
    "pose": [-4.0, 0.0, 0.0],
    "goal": {"position": [4.0, 0.0], "radius": 0.4}
  },
  "actors": [],
  "paths": [{"id": "p1", "kind": "lane", "points": [[-4.0, 0.0], [4.0, 0.0]], "width": 1.0}],
  "metadata": {}
}
```

Typical errors: moving `o1` to `[-4.0, 0.0]` gives `ego.pose: inside obstacle 'o1'`; setting
the second half extent of `o1` to `-0.1` gives `obstacles[0].half_extents[1]: must be positive`.
