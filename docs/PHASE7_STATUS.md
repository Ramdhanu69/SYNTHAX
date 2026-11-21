# Phase 7 status

**Stage 7A in progress.** Nothing is pushed. Nothing is BLOCKED.

## Next stage

Continue Stage 7A at the first item not listed under Progress (`PHASE7_PROMPT.md`).

## Progress

- 7A.1 `CarVehicle` (type `car`; params `mass`, `lateral_friction`, `speed_scale`): `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`. The three Phase 6 "known but unimplemented type" tests now use `pedestrian` instead of `car` (owner approved).
- 7A.2 `generate_junction(seed, traffic_level, config)` and `JunctionConfig` (pure data): `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`. Path kind `route` added to `schema.PATH_KINDS` (owner approved).

## Files created in Phase 7

- `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`, `docs/PHASE7_STATUS.md`
- `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`

## Phase 6 files edited in Phase 7 (owner approved, 2026-11-21)

- `src/synthax/sim/vehicles/__init__.py`: imports and exports `CarVehicle` (registers type `car`).
- `tests/test_sim_vehicles.py`, `tests/test_sim_world.py`, `tests/test_sim_parity.py`: the unimplemented-type checks use `pedestrian`, since `car` now exists. No parity check changed.
- `src/synthax/scene/schema.py`: `PATH_KINDS = ("lane", "route")`. `docs/scene_format.md` still says only `lane` (not edited).

## Decisions and values

- Interpreter: the conda one from `docs/HANDOFF.md`. Phase 5 Stage E is not done (checked 2026-11-21), so the edit freeze applies; the owner allowed the listed one-line edits to Phase 6 files.
- Car (model scale): half-extents (0.25, 0.12, 0.05) m, mass 1.2 kg, lateral friction 0.8, wheelbase 0.30 m, maximum steering 30 degrees, steering rate 3 rad/s, top speed 1.5 m/s, acceleration 2 m/s^2, braking 4 m/s^2, no reverse. Values as in the prompt, untuned.
- Car command `(steer, throttle)` in [-1, 1]: the steering angle moves toward `steer * 30 deg` at 3 rad/s; the target speed changes at `throttle * 2` m/s^2 (throttle > 0) or `throttle * 4` m/s^2 (throttle < 0), clipped to [0, 1.5]. Both are updated every physics step. The tyres track `speed_scale * target speed` and the yaw rate `measured forward speed * tan(steering) / wheelbase` through the unchanged `tyre_force_step` (robot gains and force limits).
- `speed_scale` is the car's form of `wheel_radius / nominal` (a speedometer calibration error).
- Junction geometry: 10 x 10 m arena (bounds ±5, walls), centre at the origin, arms along the axes, lane width 0.55 m, a 0.25 m sidewalk strip between each road edge and a building, so the four corner blocks are squares from ±0.8 m to the bounds and the arms are 4.2 m long. The sidewalk is my addition: with square kerbs at the road edge a car whose smallest turning radius is 0.52 m cannot make the short turn inside its lane (lane centre radius 0.275 m).
- Conflict zone: the square |x|, |y| <= 0.8 m. Stop line: across the ego's lane at y = -0.8 m (front bumper stops before it).
- Turns are 90 degree arcs of radius 0.7 m tangent to both lane centre lines (needs 23 degrees of steering), 10 segments per arc. Straight routes are two points.
- Ego: south arm, 4.0 m from the centre, heading north; goal 4.0 m out on the exit arm's outgoing lane, radius 0.4 m. Intent from `default_rng(seed)` (uniform over straight, left, right), independent of the traffic level.
- Bots: from east, north and west only (the ego's inbound lane is never used by bots); exit arm uniform over the other three (straight, left or right); spawn slots 2.6, 3.5 and 4.4 m from the centre on the inbound lane, front first, jitter ±0.1 m; speed uniform 0.5 to 0.9 m/s; `start_delay` uniform 0 to 15 s, sorted so the front bot on an arm starts first; `follow_gap` 0.5 m; last waypoint 4.7 m out on the exit arm, `on_finish: despawn`. Level 3: speeds x 1.3, follow gap 0.35 m, delays 0 to 10 s. Traffic stream `default_rng([seed, traffic_level])`. Bot counts: level 0 none, 1: 1 to 2, 2: 3 to 4, 3: 5 to 6.
- Left-hand traffic is built, then mirrored in x for `drive_side="right"` (east/west and left/right swap in ids and metadata), so a seed is the same scenario on either side.
- Coordinates and yaws are rounded to 6 decimals so the scene hash does not depend on the last bit of `sin`/`cos`. Golden hash for seed 40000, level 2 in `tests/test_junction_scene.py`.
- `metadata`: `scenario`, `seed`, `traffic_level`, `drive_side`, `intent`, `lane_width`, `sidewalk`, `zone`, `stop_line`, `bots` (per bot `from`, `to`, `turn`). Lane centre lines are paths `lane_<arm>_in` / `lane_<arm>_out` (kind `lane`).

## Measured numbers

Machine: Ryzen 5 5600H, Windows 11, Python 3.11.18, numpy 2.4.6, gymnasium 1.3.0, pybullet 3.2.5.

| Measurement | Value |
| --- | --- |
| Phase 6 tests before starting (`test_scene*.py`, `test_sim*.py`) | 329 passed |
| Car: time to 90% of top speed, full throttle | 0.81 s (target alone: 0.675 s) |
| Car: turning radius at full steer, 0.5 m/s | 0.53 m (kinematic 0.52 m) |
| Car: turning radius at full steer from 1.47 m/s, friction 0.8 / 0.4 / 0.1 | 0.53 / 0.53 / 0.69 m (understeer at low grip) |
| Car: speed after 0.5 s full throttle, 1.2 kg / 5 kg | 0.78 / 0.37 m/s |
| Car: tilt during full-throttle turns | at most 0.15 degrees |

## Known issues

- None yet.
