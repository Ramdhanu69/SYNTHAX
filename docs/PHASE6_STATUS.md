# Phase 6 status

**Stages 6A, 6B and 6C are done. Phase 6 is done except the consolidation step, which is pending: it needs Phase 5 Stage E** (`docs/HANDOFF.md` says Stage E is not done). Nothing is pushed. Nothing is BLOCKED.

## Next stage

Phase 6 is done. Next: `PHASE7_PROMPT.md` (a car at a road junction).

**Consolidation pending: needs Phase 5 Stage E.** When `docs/HANDOFF.md` says Stage E is done, do `PHASE6_PROMPT.md` Stage 6C item 8: register `Synthax-Scene-v0` in `src/synthax/__init__.py` with a string entry point (own commit, full suite), a "Scenes" section in `README.md`, an entry in `ROADMAP.md`, one line in `docs/PROGRESS.md`, and a pointer to this file in `docs/HANDOFF.md` (HANDOFF last).

## Progress

- Schema dataclasses with strict `from_dict` and `to_dict`: `src/synthax/scene/schema.py`, `src/synthax/scene/__init__.py`, `tests/test_scene_schema.py`.
- `io.py`: `scene_from_dict` (structure, then relations), `validate_scene`, `load_scene`, `dump_scene`, `scene_to_bytes`, `scene_hash`; 23 invalid-scene cases: `src/synthax/scene/io.py`, `tests/test_scene_io.py`. `Obstacle.contains` added to `schema.py`.
- `convert.py`: `level_to_scene`, `scene_to_level` (round trip equal for seeds 0 to 99, in memory and through the dict form): `src/synthax/scene/convert.py`, `tests/test_scene_convert.py`. `schema._json` keeps integers as integers (metadata).
- `raster.py`: `occupancy_grid`, `plan_route` (returns grid cells), `world_to_cell`, `cell_to_world`, `grid_shape`; arrays and routes equal the engine's for seeds 0 to 99; rotated box, cylinder and non-square cases hand-computed: `src/synthax/scene/raster.py`, `tests/test_scene_raster.py`.
- CLI: `python -m synthax.scene validate FILE | hash FILE | from-level --seed N --out FILE` (exit 1 and a message on stderr for a bad file; `from-level` imports the engine only when used): `src/synthax/scene/__main__.py`, `tests/test_scene_cli.py`.
- Example scenes `scenes/corridor.json` (staggered blocks, one lane path), `scenes/two_rooms.json` (door, two rotated crates, two poles), `scenes/level_seed_7.json` (from the converter); golden hashes in `tests/scene_hashes.json`; `tests/test_scene_files.py` checks validity, hash, canonical bytes and that a route exists from ego to goal.
- Docs: `docs/scene_format.md` (full field reference, rules, canonical form, adding a field, worked example) and `docs/seeds_scenes.md` (development 40000 to 40999, validation 50000 to 50099, held-out 60000 to 60999).
- 6B: `tyre_force_step`, `World.drive_force` copied verbatim; trajectories bit-identical at mass 0.2/5 kg and friction 0.05/1.5: `src/synthax/sim/__init__.py`, `src/synthax/sim/vehicles/__init__.py`, `src/synthax/sim/vehicles/tyre.py`, `tests/test_sim_tyre.py`.
- 6B: `Vehicle` interface, `register_vehicle`, `make_vehicle(spec, **overrides)` (car, pedestrian, drone raise `NotImplementedError`; unknown types and parameters raise `ValueError`), `DiffDriveVehicle` (params `mass`, `lateral_friction`; spawn copies `World._spawn_robot`): `src/synthax/sim/vehicles/base.py`, `src/synthax/sim/vehicles/diffdrive.py`, `tests/test_sim_vehicles.py`.
- 6B: `SceneWorld` (`load(scene, **ego_overrides)`, `reset`, `step`, `actuate`, `push`, `pose`, `velocity`, `raycast` returning distances and hit body ids, `body_name`, `contacts` returning static ids and vehicle ids, `snapshot`); bodies, raycasts, poses and contacts equal `World`'s on level scenes before and after 30 driven steps: `src/synthax/sim/scene_world.py`, `tests/test_sim_world.py`.
- 6B: `SceneEnv(scene_source, config)`, `FixedSceneSource`, `LevelSceneSource`, `as_scene_source`, registration `Synthax-Scene-v0` in `synthax/sim/__init__.py`; parity **exactly equal** (observation, reward, terminated, truncated, all 7 shared `info` keys) for level seeds 0, 1, 2, 3, 5, 17, 99 in worlds D, R, HRP, R+hidden over 120 steps (8 runs end in a collision and continue after reset), plus oracle-driven episodes to the goal (D, R+hidden, levels 0 to 2) and `scenes/level_seed_7.json`; same-seed reset repeats; spaces equal; `check_env` clean; spawn-style pickle round trip in a fresh interpreter: `src/synthax/sim/scene_env.py`, `src/synthax/sim/__init__.py`, `tests/test_sim_parity.py`.
- 6B: `docs/scene_platform.md` (architecture, running a scene, adding a vehicle type, parity results, throughput 1540 vs 1594 steps/s, ratio 1.035, measured while training ran, the known duplication).
- 6C: `Actor` interface, `WorldView`, `register_actor`/`make_actor`; scripted `Stationary`, `ConstantVelocity`, `WaypointFollower` (pure pursuit on the points, `loop`, `start_delay`, `on_finish` stop/despawn, `follow_gap` from forward rays); `SceneWorld.despawn` and `SceneWorld.despawned`: `src/synthax/sim/actors/__init__.py`, `src/synthax/sim/actors/base.py`, `src/synthax/sim/actors/scripted.py`, `src/synthax/sim/scene_world.py`, `tests/test_sim_actors.py`.
- 6C: `PolicyActor`, `register_policy`, `get_policy` (missing name: `KeyError` listing the registered names); the observation has the ego's layout without noise, aimed at the scene's ego goal; commands use the nominal wheel radius: `src/synthax/sim/actors/policy.py`, `src/synthax/sim/actors/__init__.py`, `tests/test_sim_actors.py`.
- 6C: actors in `SceneEnv` (built and reset from the scene with the actor stream, one command per control step, applied every physics step); `info["collided_with"]` (`"wall"` for any static body, else the actor id, else None) and `info["actor_collisions"]` (new actor-static and actor-actor contact pairs, checked once per control step); parity unchanged (still exact): `src/synthax/sim/scene_env.py`, `tests/test_sim_actors.py`.
- 6C: `SceneOracle` and `plan_scene_path` (route on `scene.raster` with the oracle's inflations, smoothing, densifying and pursuit law); same outcome and step count as `OraclePolicy` for level seeds 0 to 29 (world D), equal planned paths, and it reaches the goal of `two_rooms.json` in two consecutive episodes: `src/synthax/sim/oracle.py`, `tests/test_sim_oracle.py`.
- 6C: `TraceRecorder` (`record(snapshot, info)`, `to_dict`, `save`) and `load_trace`; frames hold every vehicle pose and the step's events (collision, goal, actor_collision): `src/synthax/sim/trace.py`, `tests/test_sim_trace.py`.
- 6C: `scripts/scene_demo.py` (`two_rooms` plus `crosser_left`, a waypoint follower that despawns, and `crosser_right`, constant velocity; `SceneOracle` drives; prints a text trace every 15 steps and on events; writes `runs/scene_demo_trace.json` or `--out`). Seed 0 ends in a collision with `crosser_right` after 218 steps (219 frames); the test runs it in a subprocess: `scripts/scene_demo.py`, `tests/test_sim_trace.py`.
- 6C docs: `docs/scene_platform.md` (actors, despawn, collision semantics, scene oracle, trace format, demo, the new duplication) and `docs/scene_format.md` (behaviours in the simulator, collisions, trace files).

## Files created in Phase 6

- `src/synthax/scene/__init__.py`, `src/synthax/scene/schema.py`, `src/synthax/scene/io.py`, `src/synthax/scene/convert.py`, `src/synthax/scene/raster.py`, `src/synthax/scene/__main__.py`
- `tests/test_scene_schema.py`, `tests/test_scene_io.py`, `tests/test_scene_convert.py`, `tests/test_scene_raster.py`, `tests/test_scene_cli.py`
- `scenes/corridor.json`, `scenes/two_rooms.json`, `scenes/level_seed_7.json`, `tests/scene_hashes.json`, `tests/test_scene_files.py`
- `docs/scene_format.md`, `docs/seeds_scenes.md`, `docs/PHASE6_STATUS.md`
- 6B: `src/synthax/sim/__init__.py`, `src/synthax/sim/scene_world.py`, `src/synthax/sim/scene_env.py`, `src/synthax/sim/vehicles/__init__.py`, `src/synthax/sim/vehicles/tyre.py`, `src/synthax/sim/vehicles/base.py`, `src/synthax/sim/vehicles/diffdrive.py`
- 6B: `tests/test_sim_tyre.py`, `tests/test_sim_vehicles.py`, `tests/test_sim_world.py`, `tests/test_sim_parity.py`, `docs/scene_platform.md`
- 6C: `src/synthax/sim/actors/__init__.py`, `src/synthax/sim/actors/base.py`, `src/synthax/sim/actors/scripted.py`, `src/synthax/sim/actors/policy.py`, `src/synthax/sim/oracle.py`, `src/synthax/sim/trace.py`, `scripts/scene_demo.py`
- 6C: `tests/test_sim_actors.py`, `tests/test_sim_oracle.py`, `tests/test_sim_trace.py`

## Decisions and values

- Interpreter: the conda one from HANDOFF.md. `PHASE6_PROMPT.md` and `PHASE7_PROMPT.md` were added to `.git/info/exclude` (local, not a tracked file).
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

### Stage 6B decisions

- Tests are split by module (`test_sim_tyre.py`, `test_sim_vehicles.py`, `test_sim_world.py`, `test_sim_parity.py`) so each test file is committed with the code it tests; the prompt lists the tyre, raycast and vehicle checks under `test_sim_parity.py`.
- Vehicle ids in `SceneWorld`: `"ego"` and the actor ids; an actor named `ego` is rejected at load.
- `DiffDriveVehicle` accepts `params` keys `mass` and `lateral_friction` only (defaults `RobotParams()`); in `SceneEnv` the episode's domain parameters override both, as `SynthaxEnv` does.
- `SceneEnv` uses the scene's goal radius (not `EnvConfig.goal_radius`) and scales the goal distance by the bounds diagonal (`math.hypot(w, h)`, bit-equal to `arena_size * sqrt(2)` for 10 m).
- The first scene of the source (level seed 0) fixes the ego type and the spaces; a later scene with another ego type raises `ValueError`.
- In 6B the ego touching an actor counts as `collided` (ends the episode). 6C adds `collided_with` and `actor_collisions`.
- The actor stream (`spawn(3)[2]`) is created in `reset` but nothing draws from it yet.
- Raycasts at a box corner differ from the sharp-corner value by about 4e-4 m (PyBullet collision margin); faces and cylinders are exact to 1e-6. The rotated-box test hits a face.
- `gym.make("Synthax-Scene-v0", scene_source=..., config=...)` needs `import synthax.sim` first until the 6C consolidation.

### Stage 6C decisions

- Tests are split by module as in 6B: `test_sim_actors.py` (scripted and policy actors, despawn, follow gap, actors in `SceneEnv`, collision semantics, LiDAR, determinism, streams), `test_sim_oracle.py`, `test_sim_trace.py` (trace and the demo script).
- Actor commands are physical (diffdrive: speed m/s, yaw rate rad/s), computed once per control step before the physics steps and applied on every physics step. Actors act in scene order; one that despawns is removed before the later actors look.
- Scene format version 1 has no jitter field, so no actor draws from the actor stream yet (it is passed to every `Actor.reset`). Adding jitter needs a format version 2 field.
- `PolicyActor`: version 1 gives actors no goal, so its observation aims at the scene's ego goal; no sensor noise; nominal wheel radius; previous action is its own.
- Waypoint follower constants: reach 0.15 m, slowdown 0.5 (as the oracle), arrival speed limit 1/s × distance on the last point (stop), yaw rate clipped to `config.max_yaw_rate`. `follow_gap`: 5 rays over ±0.3 rad, range front + gap + 2 m, speed limit 1/s × (gap − follow_gap). Any body ahead counts (walls too).
- Despawn: moved to (bounds.max x + 1000 + 10 × vehicle index, bounds.max y + 1000), velocity zeroed, mass 0 (static), collision mask 0. Still listed in `snapshot()`.
- `collided_with`: `"wall"` for any static body (obstacles of every tag too), which wins over an actor in the same physics step. `actor_collisions`: new (actor, static) and (actor, actor) contact pairs, read once per control step; a staying pair counts once.
- `SceneOracle` restarts its route when `env._steps == 0` (needed for a fixed scene, which is the same object every episode); it ignores actors.
- Trace: events are stored inside each frame (the prompt's top-level shape has only `scene`, `dt`, `frames`); `dt` is one control step.

## Measured numbers

Machine and software: Ryzen 5 5600H, Windows 11, Python 3.11.18, numpy 2.4.6, gymnasium 1.3.0, pybullet 3.2.5. Measured while the Phase 5 training job ran in the background.

| Measurement | Value |
| --- | --- |
| Full suite | 378 passed, 1 skipped (scipy cross-check) in 166 s; golden and layout-hash tests unchanged and passing |
| New scene tests (`tests/test_scene_*.py`) | 253 passed in about 10 s (each file under 60 s) |
| Scene grid and route against `engine.grid`, seeds 0 to 99 | arrays equal and routes equal (same cells) for all 100 |
| Level round trip, seeds 0 to 99 | equal, in memory and through the dict form |
| Invalid-scene cases | 23 rejected, each message contains the JSON path |
| `git status` after the last commit | clean (nothing from the other session was listed) |
| 6B full suite | 431 passed, 1 skipped in 264 s (training running in the background) |
| 6B new tests (`tests/test_sim_*.py`) | 53 passed; `test_sim_parity.py` about 17 s, the others under 3 s each |
| 6B parity (`SceneEnv` vs `SynthaxEnv`) | exactly equal at every step, no tolerance used (details in `docs/scene_platform.md`) |
| 6B throughput, world D, 4 s each, training running | `SynthaxEnv` 1540, `SceneEnv` 1594 control steps/s, ratio 1.035 (one run each) |
| 6C full suite | 454 passed, 1 skipped in 266 s (training may have been running) |
| 6C new tests | `test_sim_actors.py` 14 passed about 3 s; `test_sim_oracle.py` 5 passed about 19 s; `test_sim_trace.py` 4 passed about 2 s |
| 6C parity after adding actors | still exactly equal (`test_sim_parity.py` unchanged and passing) |
| 6C `SceneOracle` vs `OraclePolicy`, level seeds 0 to 29, world D | same success, collision and step count for all 30 |
| 6C demo (`scripts/scene_demo.py`, seed 0) | collision with `crosser_right` after 218 steps, 219 frames, 0 actor collisions |

## Not done

- Consolidation pending: needs Phase 5 Stage E (checked `docs/HANDOFF.md` on 2026-11-21: "Stage T (training) and Stage E (evaluation and report) are not done"). `src/synthax/__init__.py`, `README.md`, `ROADMAP.md`, `docs/PROGRESS.md` and `docs/HANDOFF.md` were not touched.

## Known issues

- `synthax.scene.convert` and `synthax.scene.raster` import `synthax.engine`, whose `__init__` imports PyBullet. `schema`, `io` and the package `__init__` do not (checked: `import synthax.scene` leaves `pybullet`, `synthax.engine` and `torch` unloaded; Gymnasium is loaded by the existing `synthax/__init__.py`).
- Actor contacts are read once per control step, so a contact shorter than one control step (33 ms) can be missed by `actor_collisions`.
- Open questions for the owner: none blocking. Behaviour keys, the `lane` path kind and the closed point tests are my reading of the prompt (see Decisions). 6C: should actors get their own goal and jitter fields in a format version 2 (the policy actor now aims at the ego goal)?
