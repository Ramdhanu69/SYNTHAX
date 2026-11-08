# Progress log

Newest first. Details of decisions and numbers are in `docs/HANDOFF.md`.

## 2026-11-08, Phase 2 (finished)

Done:

- Force-based actuation (A1): `RobotParams(mass, lateral_friction)`, `World.load(level, robot)`,
  `World.drive_force`; `SynthaxEnv` uses it. Time to 90% of 1 m/s: 0.237 s at 1 kg, 1.300 s at
  5 kg. Stopping distance from 1 m/s: 0.098 m at friction 0.8, 0.918 m at 0.05. A 100-episode
  sweep over mass 0.2 to 5 kg and friction 0.1 to 1.5 stays finite and inside, tilt under 0.4 degrees.
- Scripted oracle (A4): A* on the shared grid, line-of-sight smoothing, pure pursuit.
- Solvability report (A5): 1000 of 1000 held-out levels (seeds 10000 to 10999) solved in physics;
  1000 of 1000 on development seeds 0 to 999. `docs/solvability.md`.
- Tests: 41 pass (12 engine, 11 solvability, 12 environment, 6 actuation).
- Benchmark re-run: 2,662 env steps/s = 21,292 physics steps/s with force actuation.

## 2026-11-08, Phase 2 (partial)

Done:

- Shared occupancy grid and A* search (`src/synthax/engine/grid.py`).
- `generate_level(..., ensure_solvable=True)` redraws from the same seeded generator until a
  route exists. Seeds 0 to 99 at default settings are unchanged from Phase 1 (hash test).
  Warns when fewer obstacles than requested fit.
- `SynthaxEnv` and `EnvConfig`, registered as `Synthax-v0`. `check_env` passes with no warnings.
- Tests: 32 pass (12 engine, 11 solvability, 9 environment).
- Benchmark extended with environment and physics steps per second, recorded on a laptop.

Not done (see HANDOFF.md): force-based actuation (A1), scripted oracle (A4), 99% solvability
report on held-out seeds (A5). Success criterion 2 is therefore not yet measured.

## 2026-11-02, Phase 1

Engine core finished: `World`, seeded levels, raycast sensor, 12 tests, first throughput record.
