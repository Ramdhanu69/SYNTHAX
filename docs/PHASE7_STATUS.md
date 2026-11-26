# Phase 7 status

**Stage 7A is done** (items 1 to 6; the stretch item 7, pedestrians, is skipped). **Stage 7B is done** (items 1 to 7, and the owner's extra level 3 oracle run). Nothing is pushed. Nothing is BLOCKED.

## Next stage

**Stage 7C** (`PHASE7_PROMPT.md`), which needs an idle CPU. First run its start check: no Phase 5 training or evaluation may be running, and `docs/HANDOFF.md` must say Stage E is done. Otherwise record "7C waiting for Phase 5" here and stop. Then train `car_a_v1` with `python scripts/train_junction.py --run-name car_a_v1 --total-timesteps 2000000 --seed 0 --randomization off --traffic-levels 0,1,2` (in the background, output to `train.log`), log it in `docs/junction_training.md`, and evaluate once with `scripts/evaluate_junction.py`, using `--model oracle` for the reference.

## Progress

- 7A.1 `CarVehicle` (type `car`; params `mass`, `lateral_friction`, `speed_scale`): `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`. The three Phase 6 "known but unimplemented type" tests now use `pedestrian` instead of `car` (owner approved).
- 7A.2 `generate_junction(seed, traffic_level, config)` and `JunctionConfig` (pure data): `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`. Path kind `route` added to `schema.PATH_KINDS` (owner approved).
- 7A.3 Traffic bots `TrafficCar` (with `Track`, `SpeedController`, `pursuit_steer`, `follow_limit`), `CarSceneEnv` (car ego and car bots on `SceneEnv`), `JunctionSource`, `junction_config()` (40 s timeout): `src/synthax/sim/actors/traffic.py`, `src/synthax/sim/car_env.py`, `tests/test_junction_traffic.py`. The 200-episode bot check with the scripted driver is part of the oracle runs (7A.4).
- 7A.4 `JunctionOracle`: `src/synthax/sim/junction_oracle.py`, `tests/test_junction_oracle.py`. **Acceptance met with the first version (no tuning round needed):** 300 of 300 successes, 0 collisions, 0 timeouts (level seeds 40000 to 40099 at levels 0, 1, 2); 0 bot collisions in the 200 episodes at levels 1 and 2. No failures to explain.
- 7A.5 `scripts/run_junction_oracle.py` (`--first`, `--count`, `--levels`, `--workers`, `--chunk`, `--out`; spawn pool; Markdown with Wilson intervals by level and intent, failures table, machine and versions): `scripts/run_junction_oracle.py`, `tests/test_run_junction_oracle.py`. Report: `docs/junction_oracle.md` (2 workers, 147 s).
- 7A.6 `docs/junction.md` (first version: scenario, scale note, car model, traffic rules and levels, oracle logic and measured results).
- 7A.7 Pedestrians (stretch): **skipped.** Registering a `pedestrian` vehicle would break the three Phase 6 "unimplemented vehicle type" tests that now use `pedestrian`; it needs another owner-approved edit (to `drone`). Owner decision 2026-11-22: skip pedestrians in Phase 7.
- 7B.0 (owner request) Oracle at traffic level 3, level seeds 40000 to 40099, world D: 100 of 100 successes (Wilson 0.96 to 1.00), 0 collisions, 0 timeouts, median time to goal 18.3 s, median wait at the line 10.2 s, minimum clearance 0.241 m, 0 bot collisions (2 workers, 73 s). Appended to `docs/junction_oracle.md` as its own section.
- 7B.1-4 `JunctionEnv` (`Synthax-Junction-v0`, options `traffic_level`, `drive_side`, `perception`, `config`), observation, route-progress reward, `info` keys, streams: `src/synthax/sim/junction_env.py`, `tests/test_junction_env.py` (15 tests, about 16 s). Registration line added to `src/synthax/sim/__init__.py` (owner approved 2026-11-22).
- 7B.5 `scripts/train_junction.py` (PPO as specified; imports `TrainConfig`, `EpisodeRates`, `Validation`, `Tee`, `git_commit`, `latest_checkpoint` from `scripts/train.py`, which imports cleanly; its only side effect is registering `Synthax-v0`), `tests/test_train_junction.py` (2,048-step smoke run on 2 environments, about 27 s). `--resume` checked by hand (1,024 then 2,048 steps).
- 7B.6 `scripts/evaluate_junction.py` (worlds D, R, E, T+; `--model <zip>` with `--vecnormalize`, or `--model oracle` for the 7C reference; `--workers`, `--start-seed` default 60000, `--levels` default 300; JSON per episode and Markdown with Wilson intervals by world, intent and traffic level), `tests/test_evaluate_junction.py` (untrained policy in all four worlds and the oracle in D and T+, on development seeds 40000 and 40001, about 35 s).
- 7B.7 `docs/junction.md` updated: the sidewalk (kept, owner approved), the level 3 oracle result, the environment contract (options, action, observation table, reward, episode end, `info`, random streams, speed), training and evaluation, the oracle example on `JunctionEnv`.

## Files created in Phase 7

- `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`, `docs/PHASE7_STATUS.md`
- `src/synthax/scene/scenarios/__init__.py`, `src/synthax/scene/scenarios/junction.py`, `tests/test_junction_scene.py`
- `src/synthax/sim/actors/traffic.py`, `src/synthax/sim/car_env.py`, `tests/test_junction_traffic.py`
- `src/synthax/sim/junction_oracle.py`, `tests/test_junction_oracle.py`
- `scripts/run_junction_oracle.py`, `tests/test_run_junction_oracle.py`, `docs/junction_oracle.md`, `docs/junction.md`
- 7B: `src/synthax/sim/junction_env.py`, `tests/test_junction_env.py`, `scripts/train_junction.py`, `tests/test_train_junction.py`, `scripts/evaluate_junction.py`, `tests/test_evaluate_junction.py`
- Performance pass: `scripts/junction_fingerprint.py`

## Phase 6 files edited in Phase 7 (owner approved, 2026-11-21)

- `src/synthax/sim/vehicles/__init__.py`: imports and exports `CarVehicle` (registers type `car`).
- `tests/test_sim_vehicles.py`, `tests/test_sim_world.py`, `tests/test_sim_parity.py`: the unimplemented-type checks use `pedestrian`, since `car` now exists. No parity check changed.
- `src/synthax/sim/__init__.py` (2026-11-22): one line registering `Synthax-Junction-v0` with the string entry point `synthax.sim.junction_env:JunctionEnv`.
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
- `JunctionEnv(traffic_level=(0, 1, 2), drive_side="left", perception="lidar+tracks", config=None)`: subclass of `CarSceneEnv`; `config` defaults to `junction_config()` (40 s). Default traffic levels (0, 1, 2), the 7C training mix. Traffic levels outside 0 to 3 and unknown perceptions raise `ValueError`.
- Observation (39 values with `lidar+tracks`; 27 with `lidar`, 23 with `tracks`, because a missing sensor's block is left out, not zeroed): LiDAR / 6 m; cross-track error / 1 m (signed, positive left of the route); heading error / pi; route fraction left; intent one-hot (straight, left, right); speed / 1.5 m/s; yaw rate / 2.89 rad/s (1.5 x tan 30 deg / 0.30); steering / 30 deg; previous action; 3 tracks x (rel x, rel y) / 6 m and (rel vx, rel vy) / 3 m/s in the ego frame, nearest first by centre distance, within 6 m, zero padded. Everything clipped to [-1, 1].
- Route position: projection of the ego centre on `ego_route` (the 7A `Track`, 0.05 m points), searched only from the last position to 1 m ahead, so it never goes backwards. Reward = `progress_weight` x (position change) - `time_penalty` - `collision_penalty` + `goal_bonus` (1, 0.01, 10, 10 from `EnvConfig`).
- Tracks: true bot pose and world velocity (PyBullet base velocity), minus the ego's; each track is dropped with probability `lidar_dropout` and its position noised with `lidar_noise_std`, both from the episode's noise generator (the one the LiDAR uses); velocities are not noised. Despawned bots are skipped; bots waiting for their start delay are tracked (standing still).
- `info["traffic_level"]` and `info["intent"]` come from the scene metadata.
- Streams: unchanged from `SceneEnv`; the traffic only touches the level seed. Test: the `domain_params` of three successive episodes are equal at traffic levels 0, 1 and 3 for the same environment seed.
- `train_junction.py`: `JunctionTrainConfig` subclasses `train.py`'s `TrainConfig` with the junction defaults (linear learning rate, reward-only `VecNormalize`, validation every 250,000 steps on 100 levels from 50000, `traffic_levels`). `JunctionValidation` subclasses `train.py`'s `Validation` and swaps its `Synthax-v0` environment for a `JunctionEnv` in the run's world (the parent builds and the child closes one throwaway `Synthax-v0` environment; this avoids editing `train.py`). Training level seeds are drawn by each environment (0 to 2^31 - 2), as in Phase 5.
- `evaluate_junction.py`: worlds D (nominal, levels 0 to 2 cycled), R (k = 1, levels 0 to 2), E (k = 3, levels 0 to 2), T+ (nominal, level 3); environment seed = level seed; `collided_with` reduced to `wall` or `bot`; `--model oracle` runs `JunctionOracle` in place of a policy.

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
| Oracle, seeds 40000 to 40099 at level 3 (world D, owner request) | 100 successes (Wilson 0.96 to 1.00), 0 collisions, 0 timeouts; median time to goal 18.3 s; median wait at the line 10.2 s; minimum clearance 0.241 m; 0 bot collisions; 2 workers, 73 s |
| `JunctionEnv` with the oracle, one process, level seeds 40000 to 40002 (one other Python process running, not a clean benchmark) | level 0: about 920 control steps/s; level 2: about 390 |
| 7B new test files | `test_junction_env.py` 15 passed (about 16 s), `test_train_junction.py` 1 (about 27 s), `test_evaluate_junction.py` 2 (about 35 s) |
| 7B full suite (end of stage) | 523 passed, 1 skipped (scipy cross-check) in 242 s; Phase 6 parity tests pass unchanged |

## Performance pass (2026-11-26)

Goal: a faster junction environment with unchanged behaviour. Only Phase 6 and 7 files are edited, and every change must keep the fingerprint digest bit-identical.

- Fingerprint: `python scripts/junction_fingerprint.py` runs `JunctionOracle` through `JunctionEnv` on level seeds 40000 to 40009 (environment seed = level seed) at traffic levels 0, 1, 2 and 3 with nominal parameters, plus the same seeds at level 2 with randomization on (k = 1): 50 episodes, 16,599 control steps. It hashes the observation bytes, the reward and the info of every reset and step into one SHA-256.
- Baseline digest `ad0be6d336734889754c442dfb1d7865681f045f9fd5eeaea1f303e85b04685e`, the same in two runs. Platform: `Windows-10-10.0.26300-SP0` (Windows 11 Home), AMD64 Family 25 Model 80 (Ryzen 5 5600H), Python 3.11.18, numpy 2.4.6, gymnasium 1.3.0, pybullet 3.2.5. This is a record, not a golden test: another platform or library version may give another digest.
- Profile before optimising: cProfile of one oracle episode on `JunctionEnv(2)`, level seed and environment seed 40000, reset included (261 control steps, 3 bots, no wait at the line; 0.81 s under the profiler). Top 10 by own time:

| # | Function | Calls | Own time (s) | Cumulative (s) |
| --- | --- | --- | --- | --- |
| 1 | `pybullet.stepSimulation` | 2,088 | 0.088 | 0.088 |
| 2 | `pybullet.getBasePositionAndOrientation` | 23,111 | 0.059 | 0.059 |
| 3 | `tyre_force_step` (`sim/vehicles/tyre.py`) | 8,352 | 0.053 | 0.142 |
| 4 | `Track.project` (`sim/actors/traffic.py`) | 4,392 | 0.052 | 0.104 |
| 5 | `pybullet.getBaseVelocity` | 18,280 | 0.045 | 0.045 |
| 6 | `CarVehicle.actuate` (`sim/vehicles/car.py`) | 8,352 | 0.044 | 0.313 |
| 7 | `Vehicle.pose` (`sim/vehicles/base.py`) | 14,759 | 0.036 | 0.098 |
| 8 | `pybullet.rayTestBatch` | 262 | 0.024 | 0.024 |
| 9 | `Vehicle.velocity` (`sim/vehicles/base.py`) | 9,054 | 0.021 | 0.106 |
| 10 | `builtins.min` | 70,693 | 0.020 | 0.020 |

  By cumulative time: car actuation (every physics step, ego and bots) 0.31 s, bot decisions (`TrafficCar.act`) 0.11 s, observation 0.10 s, physics 0.09 s, oracle 0.07 s. For comparison (not the recorded profile), level 3 seed 40000 (6 bots, 459 of 719 steps waiting at the line) spends 34% in car actuation, 22% in the bots, 17% in the oracle (mostly `clear_to_go` and `ego_sweep`, rebuilt every waiting step), 9% in physics and 9% in the observation. Car actuation read the body state twice per physics step (`Vehicle.velocity()`, then `tyre_force_step`).
- Optimisations, one commit each. After each one the fingerprint digest was unchanged, and it was the same in all six timing runs below.
  1. Car actuation reads the body state once per physics step and hands it to the tyre step (`body_state` in `sim/vehicles/tyre.py`; the reads and the arithmetic of `World.drive_force` are unchanged).
  2. `WorldView` caches poses and velocities for one control step (bots asked for the same poses many times). `SceneEnv._actor_commands` makes a new view after a despawn, because the despawned body moved.
  3. `Track.project` and `Track.at` call the array methods (`searchsorted`, `argmin`) instead of the numpy functions and their dispatch wrapper, and `at` returns precomputed `(x, y, heading)` tuples.
  4. `follow_limit` skips the projection of a vehicle that is farther from the route point at `s` than the window length plus `CORRIDOR` plus 0.1 m. Every window point lies within the window length of that point (a chord is never longer than its arc), so such a vehicle can never pass the corridor test. Before, despawned bots 1000 m away were projected every step.
  5. `JunctionOracle.clear_to_go` reuses the ego sweep (and its times, cosines and sines) while the route position is unchanged, which is the case while the ego waits at the line.
- Level 3 profile (seed 40000, 719 steps) after the five changes: 1.78 M function calls (was 2.49 M); `getBasePositionAndOrientation` 52,298 calls (was 100,553), `getBaseVelocity` 39,190 (was 71,486), `Track.project` 20,001 (was 29,114).
- Speed, control steps/s with the oracle driving (`scripts/junction_fingerprint.py`, one process, oracle and hashing included). The baseline is commit `5405d96`'s `src` unpacked outside the repository (so the working tree never changed), run alternately with the optimised code, three runs each; the table gives medians. **No training job was running**: there was no other Python process before or after the runs. The desktop was in use (browser, IDE), so single runs differ from the median by up to 18%.

| Run | Before | After | Change |
| --- | --- | --- | --- |
| Level 0 | 1,485 | 1,638 | +10% |
| Level 1 | 885 | 1,023 | +16% |
| Level 2 | 606 | 760 | +25% |
| Level 3 | 443 | 587 | +33% |
| Level 2, randomization k = 1 | 585 | 753 | +29% |
| All 16,599 steps | 602 | 784 | +30% |

- Left as it is: the remaining time is mostly PyBullet calls (car actuation, one state read and two force calls per vehicle per physics step; `stepSimulation`; the LiDAR `rayTestBatch`, whose wrapper copies the frozen engine) and numpy in the oracle's gap check. `SceneEnv._info` rebuilds `domain_params` with `dataclasses.asdict` every step (about 2.5% of the level 3 profile). Not changed, because it is generic `SceneEnv` code, not the bots or the junction logic.
- Tests after the pass: `pytest tests/test_scene*.py tests/test_sim*.py tests/test_junction*.py -q`: 393 passed in 62 s (Phase 6 parity tests included).

## Known issues

- Speed: junction episodes are slower than plain scenes. Every car runs Python each physics step (actuation), and every bot and the oracle run route logic each control step. After the performance pass (above), one `JunctionEnv` process with the oracle runs at about 1,640 control steps/s at level 0 and 590 at level 3 (was 1,490 and 440). What remains is mostly PyBullet calls. 7C training throughput is not measured yet.
- `info["min_clearance"]` and the actor collision count are read once per control step (33 ms), not every physics step.
- `docs/scene_format.md` (Phase 6) still lists only the path kind `lane`; `route` is documented in `docs/junction.md`. Not edited because of the freeze.
- `CarSceneEnv` builds `SceneEnv`'s registry actors in `reset` and then replaces them with `TrafficCar` bots (no actor draws from the actor stream, so this changes no random stream). A small hook in `SceneEnv` would be cleaner but needs a Phase 6 edit.
- The oracle's throttle reads the car's own target speed (privileged), and its gap check assumes nominal acceleration; under randomization (7C's worlds R and E) it is a reference, not tuned.
- Training level seeds are drawn by each environment from 0 to 2^31 - 2, so a training episode can fall in the validation or held-out ranges (probability about 1e-5 per episode), as in Phase 5.
- Tracks are sorted and cut by centre distance, not closest points; track velocities are not noised.
- `train_junction.py`'s validation builds and closes one unused `Synthax-v0` environment, a side effect of reusing `train.py`'s `Validation` without editing it.

## Owner answers (2026-11-22)

- Registering `Synthax-Junction-v0` in `synthax/sim/__init__.py`: yes, one line (done).
- The 0.25 m sidewalk: keep it and document it in `docs/junction.md` (done).
- Pedestrians: skip in Phase 7; no change needed.
- Extra: run the oracle on 100 seeds at traffic level 3 and record it in `docs/junction_oracle.md` (done).

## Open questions for the owner

- None before 7C. 7C's start check decides whether training may begin (Phase 5 Stage E must be done and no Phase 5 job running).
