# Phase 7 status

**Stage 7A in progress.** Nothing is pushed. Nothing is BLOCKED.

## Next stage

Continue Stage 7A at the first item not listed under Progress (`PHASE7_PROMPT.md`).

## Progress

- 7A.1 `CarVehicle` (type `car`; params `mass`, `lateral_friction`, `speed_scale`): `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`. The three Phase 6 "known but unimplemented type" tests now use `pedestrian` instead of `car` (owner approved).

## Files created in Phase 7

- `src/synthax/sim/vehicles/car.py`, `tests/test_sim_car.py`, `docs/PHASE7_STATUS.md`

## Phase 6 files edited in Phase 7 (owner approved, 2026-11-21)

- `src/synthax/sim/vehicles/__init__.py`: imports and exports `CarVehicle` (registers type `car`).
- `tests/test_sim_vehicles.py`, `tests/test_sim_world.py`, `tests/test_sim_parity.py`: the unimplemented-type checks use `pedestrian`, since `car` now exists. No parity check changed.

## Decisions and values

- Interpreter: the conda one from `docs/HANDOFF.md`. Phase 5 Stage E is not done (checked 2026-11-21), so the edit freeze applies; the owner allowed the listed one-line edits to Phase 6 files.
- Car (model scale): half-extents (0.25, 0.12, 0.05) m, mass 1.2 kg, lateral friction 0.8, wheelbase 0.30 m, maximum steering 30 degrees, steering rate 3 rad/s, top speed 1.5 m/s, acceleration 2 m/s^2, braking 4 m/s^2, no reverse. Values as in the prompt, untuned.
- Car command `(steer, throttle)` in [-1, 1]: the steering angle moves toward `steer * 30 deg` at 3 rad/s; the target speed changes at `throttle * 2` m/s^2 (throttle > 0) or `throttle * 4` m/s^2 (throttle < 0), clipped to [0, 1.5]. Both are updated every physics step. The tyres track `speed_scale * target speed` and the yaw rate `measured forward speed * tan(steering) / wheelbase` through the unchanged `tyre_force_step` (robot gains and force limits).
- `speed_scale` is the car's form of `wheel_radius / nominal` (a speedometer calibration error).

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
