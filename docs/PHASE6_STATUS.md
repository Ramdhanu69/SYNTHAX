# Phase 6 status

Stage 6A in progress. Nothing is pushed. Nothing is BLOCKED.

## Next stage

Finish Stage 6A (see Progress), then 6B.

## Progress

- Schema dataclasses with strict `from_dict` and `to_dict`: `src/synthax/scene/schema.py`, `src/synthax/scene/__init__.py`, `tests/test_scene_schema.py`.
- `io.py`: `scene_from_dict` (structure, then relations), `validate_scene`, `load_scene`, `dump_scene`, `scene_to_bytes`, `scene_hash`; 23 invalid-scene cases: `src/synthax/scene/io.py`, `tests/test_scene_io.py`. `Obstacle.contains` added to `schema.py`.
- `convert.py`: `level_to_scene`, `scene_to_level` (round trip equal for seeds 0 to 99, in memory and through the dict form): `src/synthax/scene/convert.py`, `tests/test_scene_convert.py`. `schema._json` keeps integers as integers (metadata).
- `raster.py`: `occupancy_grid`, `plan_route` (returns grid cells), `world_to_cell`, `cell_to_world`, `grid_shape`; arrays and routes equal the engine's for seeds 0 to 99; rotated box, cylinder and non-square cases hand-computed: `src/synthax/scene/raster.py`, `tests/test_scene_raster.py`.
- CLI: `python -m synthax.scene validate FILE | hash FILE | from-level --seed N --out FILE` (exit 1 and a message on stderr for a bad file; `from-level` imports the engine only when used): `src/synthax/scene/__main__.py`, `tests/test_scene_cli.py`.
- Example scenes `scenes/corridor.json` (staggered blocks, one lane path), `scenes/two_rooms.json` (door, two rotated crates, two poles), `scenes/level_seed_7.json` (from the converter); golden hashes in `tests/scene_hashes.json`; `tests/test_scene_files.py` checks validity, hash, canonical bytes and that a route exists from ego to goal.
- Docs: `docs/scene_format.md` (full field reference, rules, canonical form, adding a field, worked example) and `docs/seeds_scenes.md` (development 40000 to 40999, validation 50000 to 50099, held-out 60000 to 60999).

## Files created in Phase 6

- `src/synthax/scene/__init__.py`, `src/synthax/scene/schema.py`, `src/synthax/scene/io.py`, `src/synthax/scene/convert.py`, `src/synthax/scene/raster.py`, `src/synthax/scene/__main__.py`
- `tests/test_scene_schema.py`, `tests/test_scene_io.py`, `tests/test_scene_convert.py`, `tests/test_scene_raster.py`, `tests/test_scene_cli.py`
- `scenes/corridor.json`, `scenes/two_rooms.json`, `scenes/level_seed_7.json`, `tests/scene_hashes.json`, `tests/test_scene_files.py`
- `docs/scene_format.md`, `docs/seeds_scenes.md`, `docs/PHASE6_STATUS.md`

## Decisions and values

- `PHASE6_PROMPT.md` and `PHASE7_PROMPT.md` were added to `.git/info/exclude` (local, not a tracked file).
- Behaviour keys by type (the prompt shows only `waypoints`): `stationary` none; `constant_velocity` `speed` (required), `start_delay`; `waypoints` `points`, `speed` (required), `loop`, `on_finish`, `start_delay`, `follow_gap`; `policy` `name` (required). `to_dict` writes every key of the type, so each scene has one canonical form.
- Required top-level keys: `format`, `version`, `bounds`, `ego`. Optional with defaults: `name`, `description`, `obstacles`, `actors`, `paths`, `metadata`. `vehicle.params` is optional (default `{}`).
- Obstacle `yaw` exists only on boxes; `height` defaults to 0.5, `tag` to "". Cylinders reject `yaw`.
- Path `kind`: only `lane` for now.
- Boundary wall ids are `wall_top`, `wall_bottom`, `wall_right`, `wall_left`; they are not stored in `scene.obstacles`.
- `scene.schema` repeats `WALL_THICKNESS` (0.3) and the default height (0.5) instead of importing the engine; a test compares them with the engine's.

- "Inside an obstacle" and "inside the bounds" are closed tests on the point (edge counts as inside). A point on the bounds edge is not rejected for touching a boundary wall: floating point puts it a hair outside the wall box.
- `load_scene` also rejects duplicate JSON keys, `NaN`/`Infinity` literals and invalid JSON, all as `SceneError`.
- `validate_scene(scene)` re-parses `scene.to_dict()`, so a directly built scene gets every rule.
- `level_to_scene`: obstacle ids `o1`, `o2`, ... in generator order, tag `obstacle`, goal radius 0.4 (`EnvConfig.goal_radius`), `metadata = {"level_seed": seed}`, name `level_seed_<seed>`. `scene_to_level` takes the seed from `metadata.level_seed` (0 if absent) and ignores actors and paths.

## Known issues

- `synthax.scene.convert` and `synthax.scene.raster` (later items) import `synthax.engine`, whose `__init__` imports PyBullet. `schema` and `io` do not.
