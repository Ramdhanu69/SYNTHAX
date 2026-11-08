# Progress log

Newest first. Details of decisions and numbers are in `docs/HANDOFF.md`.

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
