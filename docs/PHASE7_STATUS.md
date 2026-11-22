# Phase 7 status

**Stage 7A is done** (items 1 to 6; the stretch item 7, pedestrians, is skipped). Nothing is pushed. Nothing is BLOCKED.

## Next stage

**Stage 7B** (`PHASE7_PROMPT.md`): `JunctionEnv` as a subclass of `CarSceneEnv` (itself a `SceneEnv` subclass in `src/synthax/sim/car_env.py`), registered as `Synthax-Junction-v0` in `synthax/sim/__init__.py`'s import chain (a Phase 6 file: needs the owner's approval under the edit freeze, as the 7A edits did); then `scripts/train_junction.py`, `scripts/evaluate_junction.py` and the `docs/junction.md` update. Reuse `JunctionSource`, `junction_config()`, `info["min_clearance"]` and `JunctionOracle` from 7A.

## Progress

- 7A.1 `CarVehicle` (type `car`; params `mass`, `lateral_friction`, `speed_scale`): `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`. The three Phase 6 "known but unimplemented type" tests now use `pedestrian` instead of `car` (owner approved).
- 7A.2 `generate_junction(seed, traffic_level, config)` and `JunctionConfig` (pure data): `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`. Path kind `route` added to `schema.PATH_KINDS` (owner approved).
- 7A.3 Traffic bots `TrafficCar` (with `Track`, `SpeedController`, `pursuit_steer`, `follow_limit`), `CarSceneEnv` (car ego and car bots on `SceneEnv`), `JunctionSource`, `junction_config()` (40 s timeout): `src/synthax/sim/actors/traffic.py`, `src/synthax/sim/car_env.py`, `tests/test_junction_traffic.py`. The 200-episode bot check with the scripted driver is part of the oracle runs (7A.4).
- 7A.4 `JunctionOracle`: `src/synthax/sim/junction_oracle.py`, `tests/test_junction_oracle.py`. **Acceptance met with the first version (no tuning round needed):** 300 of 300 successes, 0 collisions, 0 timeouts (level seeds 40000 to 40099 at levels 0, 1, 2); 0 bot collisions in the 200 episodes at levels 1 and 2. No failures to explain.
- 7A.5 `scripts/run_junction_oracle.py` (`--first`, `--count`, `--levels`, `--workers`, `--chunk`, `--out`; spawn pool; Markdown with Wilson intervals by level and intent, failures table, machine and versions): `scripts/run_junction_oracle.py`, `tests/test_run_junction_oracle.py`. Report: `docs/junction_oracle.md` (2 workers, 147 s).
- 7A.6 `docs/junction.md` (first version: scenario, scale note, car model, traffic rules and levels, oracle logic and measured results).
- 7B.0 (owner request) Oracle at traffic level 3, level seeds 40000 to 40099, world D: 100 of 100 successes (Wilson 0.96 to 1.00), 0 collisions, 0 timeouts, median time to goal 18.3 s, median wait at the line 10.2 s, minimum clearance 0.241 m, 0 bot collisions (2 workers, 73 s). Appended to `docs/junction_oracle.md` as its own section.
- 7B.1-4 `JunctionEnv` (`Synthax-Junction-v0`, options `traffic_level`, `drive_side`, `perception`, `config`), observation, route-progress reward, `info` keys, streams: `src/synthax/sim/junction_env.py`, `tests/test_junction_env.py` (15 tests, about 16 s). Registration line added to `src/synthax/sim/__init__.py` (owner approved 2026-11-22).
- 7B.5 `scripts/train_junction.py` (PPO as specified; imports `TrainConfig`, `EpisodeRates`, `Validation`, `Tee`, `git_commit`, `latest_checkpoint` from `scripts/train.py`, which imports cleanly; its only side effect is registering `Synthax-v0`), `tests/test_train_junction.py` (2,048-step smoke run on 2 environments, about 27 s). `--resume` checked by hand (1,024 then 2,048 steps).
- 7B.6 `scripts/evaluate_junction.py` (worlds D, R, E, T+; `--model <zip>` with `--vecnormalize`, or `--model oracle` for the 7C reference; `--workers`, `--start-seed` default 60000, `--levels` default 300; JSON per episode and Markdown with Wilson intervals by world, intent and traffic level), `tests/test_evaluate_junction.py` (untrained policy in all four worlds and the oracle in D and T+, on development seeds 40000 and 40001, about 35 s).
- 7B.7 `docs/junction.md` updated: the sidewalk (kept, owner approved), the level 3 oracle result, the environment contract (options, action, observation table, reward, episode end, `info`, random streams, speed), training and evaluation, the oracle example on `JunctionEnv`.
- 7A.7 Pedestrians (stretch): **skipped.** Registering a `pedestrian` vehicle would break the three Phase 6 "unimplemented vehicle type" tests that now use `pedestrian`; it needs another owner-approved edit (to `drone`).

## Files created in Phase 7

- `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`, `docs/PHASE7_STATUS.md`
- `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`
- `src/synthax/sim/actors/traffic.py`, `src/synthax/sim/car_env.py`, `tests/test_junction_traffic.py`
- `src/synthax/sim/junction_oracle.py`, `tests/test_junction_oracle.py`
- `scripts/run_junction_oracle.py`, `tests/test_run_junction_oracle.py`, `docs/junction_oracle.md`, `docs/junction.md`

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
- Bots are `TrafficCar`, a subclass of `WaypointFollower` that `CarSceneEnv` uses for car actors with a `waypoints` behaviour (not put in the actor registry, so diffdrive actors keep `WaypointFollower`). The Phase 6 follower could not be reused unchanged: it outputs diffdrive (speed, yaw rate) commands, and its gap rays see walls, so a bot stops 0.5 m short of the boundary wall and never reaches its despawn point (the exit arms end 0.3 m from the wall).
- `TrafficCar`: pure pursuit (lookahead 0.5 m) to a steering angle; speed = min(behaviour speed, sqrt(1.5 m/s^2 / |curvature|), follow limit, zone limit); a `SpeedController` turns the wanted speed into throttle by replaying the car's own target-speed update (exact, tested). Following: vehicles within 0.35 m of the route ahead and heading within 75 degrees of it; limit 1/s x (gap - follow_gap), as `WaypointFollower`. Arrival: despawn when 0.15 m from the route end.
- Junction rule (bots only, from the scene's `metadata.zone` and `metadata.bots`): a bot whose front is within 0.8 m of the zone waits (stopping 0.25 m before it, braking law sqrt(2 x 3 m/s^2 x distance)) while a bot from another arm claims the zone, or while a bot from another arm with a lower scene index is also about to enter. A bot claims the zone when its front is inside it, or while it moves faster than 0.05 m/s with its front within v^2 / (2 x 3 m/s^2) + 0.1 m of the entry. A waiting bot keeps waiting until the zone is free even if its speed would look like a claim. Bots never wait for the ego. First version (the stop-free claim) let two bots enter together, and a claim at standstill deadlocked three waiting bots; both fixed before the commit.
- `CarSceneEnv`: action `(steer, throttle)` goes to the car unchanged (after the delay, backlash and vibration of `SceneEnv`); domain parameters set `mass`, `lateral_friction` and `speed_scale = wheel_radius / EnvConfig.wheel_radius`; `info["min_clearance"]` = smallest closest-points distance from the ego to any active actor, read once per control step, capped at 6 m. SceneEnv builds registry actors in `reset` and `CarSceneEnv` replaces them (no actor draws from the actor stream). Observation, reward and termination are still `SceneEnv`'s until `JunctionEnv` (7B).
- `JunctionOracle` (tuning round 0, untuned): pure pursuit on `ego_route` (lookahead 0.5 m), cruise 1.0 m/s, lateral acceleration 1.5 m/s^2; approaches the stop line with sqrt(2 x 1.5 m/s^2 x distance) so the front bumper stops 0.05 m before it, then waits until `clear_to_go()`. Gap check: ego swept from rest along its route (0.2 s reaction, 1.0 m/s^2, at most 1.0 m/s, 0.1 s steps) until its rear is 0.2 m past the zone; each active bot may be anywhere from its current route position to the farthest it could reach (start delay, speed rising at 2 m/s^2 to max(current, route speed)), 0.5 s early; conflict when such a place is within 0.85 m along and 0.45 m across the ego's predicted pose. While going: follows cars heading the same way (gap 0.3 m) and brakes for anything on the route (gap 0.1 m). Throttle from the car's own target speed (privileged).
- `JunctionSource(traffic_level)`: `scene(level_seed)` = `generate_junction(level_seed, level)`; a tuple of levels is cycled by `level_seed % len(levels)`.

## Measured numbers

Machine: Ryzen 5 5600H, Windows 11, Python 3.11.18, numpy 2.4.6, gymnasium 1.3.0, pybullet 3.2.5.

| Measurement | Value |
| --- | --- |
| Phase 6 tests before starting (`test_scene*.py`, `test_sim*.py`) | 329 passed |
| 7A full suite (end of stage) | 505 passed, 1 skipped (scipy cross-check) in 264 s; Phase 6 parity tests pass with only the `car` to `pedestrian` swap in the unimplemented-type check |
| 7A new test files | `test_sim_car.py` 22 passed (about 6 s), `test_junction_scene.py` 13 (about 3 s), `test_junction_traffic.py` 8 (about 22 s), `test_junction_oracle.py` 7 (about 9 s), `test_run_junction_oracle.py` 2 (about 5 s) |
| Car: time to 90% of top speed, full throttle | 0.81 s (target alone: 0.675 s) |
| Car: turning radius at full steer, 0.5 m/s | 0.53 m (kinematic 0.52 m) |
| Car: turning radius at full steer from 1.47 m/s, friction 0.8 / 0.4 / 0.1 | 0.53 / 0.53 / 0.69 m (understeer at low grip) |
| Car: speed after 0.5 s full throttle, 1.2 kg / 5 kg | 0.78 / 0.37 m/s |
| Car: tilt during full-throttle turns | at most 0.15 degrees |
| Bots with a parked ego, seeds 40000 to 40029, levels 1, 2, 3 (90 episodes, 40 s each) | 0 bot collisions, every bot despawned, ego never touched; about 730 control steps/s |
| Oracle, seeds 40000 to 40099 x levels 0, 1, 2 (300 episodes, world D) | 300 successes (Wilson 0.99 to 1.00), 0 collisions, 0 timeouts; median time to goal 8.7 s; minimum clearance to a bot 0.243 m; 0 bot collisions (`docs/junction_oracle.md`) |
| Oracle waits at the stop line longer than 0.1 s (same seeds) | level 1: 21 of 100 episodes (mean 0.8 s, max 12.2 s); level 2: 45 of 100 (mean 2.6 s, max 15.6 s) |
| Oracle at level 2, one process, while the 2-worker run used the CPU | about 135 control steps/s (not a clean benchmark) |

## Known issues

- Speed: the bots' Python logic (route projections for the junction rule and following, every control step) makes junction episodes slower than plain scenes: about 730 control steps/s with a parked ego (one process, while nothing else ran) and about 135 steps/s with the oracle at level 2 (measured while 2 other workers ran). Worth a clean benchmark and possibly caching before 7B training.
- `info["min_clearance"]` and the actor collision count are read once per control step (33 ms), not every physics step.
- `docs/scene_format.md` (Phase 6) still lists only the path kind `lane`; `route` is documented in `docs/junction.md`. Not edited because of the freeze.
- `CarSceneEnv` builds `SceneEnv`'s registry actors in `reset` and then replaces them with `TrafficCar` bots (no actor draws from the actor stream, so this changes no random stream). A small hook in `SceneEnv` would be cleaner but needs a Phase 6 edit.
- The oracle's throttle reads the car's own target speed (privileged), and its gap check assumes nominal acceleration; under randomization (7C's worlds R and E) it is a reference, not tuned.

## Open questions for the owner

- 7B must register `Synthax-Junction-v0` inside `synthax/sim/__init__.py` (a Phase 6 file). May I make that one-line edit, as with the 7A edits?
- The 0.25 m sidewalk between road and buildings is my addition (see Decisions). Keep it?
- Pedestrians (stretch) need `pedestrian` to become a real vehicle type, so the three Phase 6 unimplemented-type tests would switch to `drone`. Do it later, or drop the stretch?
