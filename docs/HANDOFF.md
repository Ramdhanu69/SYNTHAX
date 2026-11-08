# Handoff: Phase 2, written 2026-11-08

Branch `phase-2-env`. Written by Sonnet 5.5 at the owner's request, doing only the
easier parts of `docs/NEXT_STAGE_PROMPT.md`. The hard parts (A1, A4, A5) are for a
stronger model.

## Done

| Item | Commit | What |
| --- | --- | --- |
| Setup | `41bd343` | Moved `NEXT_STAGE_PROMPT.md` into `docs/`; `.tools/` is git-ignored |
| A3 | `b543d1c` | `engine/grid.py` (occupancy grid, A*), `ensure_solvable`, obstacle warning, hash regression |
| A2 | `e8fafc3` | `env/` package, `SynthaxEnv`, `EnvConfig`, `Synthax-v0`, `World.robot_velocity()` |
| A6 tests | `dcf7449` | `tests/test_env.py` (9 tests); `tests/test_solvability.py` came with A3 (11 tests) |
| A6 bench | `49ab067` | `scripts/benchmark.py` env steps/s and physics steps/s; entry in `docs/benchmarks.md` |
| A7 | `1a11f73` | README, ROADMAP, `docs/PROGRESS.md` (did not exist; created) |
| B1 | `289d91f` | `.github/workflows/ci.yml` (**not run on GitHub**; YAML parsed locally only) |
| B2, B3 | `8b76a52` | `docs/seeds.md`; `docs/evaluation.md` headed DRAFT, no evaluation code |

The commit that adds this file follows `8b76a52`.

## Skipped (by instruction, not stubbed)

- **A1** force-based actuation, `RobotParams`, mass/friction acceptance tests, stability sweep.
- **A4** oracle (`src/synthax/oracle/`: A* planner use, path smoothing, pure pursuit, `OraclePolicy`).
- **A5** `scripts/solvability_report.py` and the 99% gate on held-out seeds 10000 to 10999.
- The oracle test in `tests/test_env.py` and the mass/friction tests (they depend on the above).

Nothing is BLOCKED. No item failed three times.

## Decisions

**Time and action** (all in `EnvConfig`, `src/synthax/env/synthax_env.py`)

| Setting | Value |
| --- | --- |
| Physics / control | 240 Hz / 30 Hz, 8 substeps; `__post_init__` raises `ValueError` if not a whole ratio |
| Episode limit | 30 s = 900 control steps |
| Wheel radius, track width, max wheel speed | 0.05 m, 0.3 m, 20 rad/s |
| Max forward speed, max yaw rate (derived) | 1.0 m/s, 6.667 rad/s |
| Action | `Box(-1, 1, (2,))` = (left, right) wheel speed; `speed = r(L+R)/2`, `yaw = r(R-L)/track`; clipped to [-1, 1] |
| Level | arena 10 m, 6 obstacles |
| LiDAR | 16 beams, 6 m range, 360 degrees (existing `World.raycast`) |
| Goal radius | 0.4 m |

**Observation**, 23 float32 values (`lidar_beams + 7`):

| Index | Value |
| --- | --- |
| 0 to 15 | LiDAR distance / 6 m, in [0, 1] (minimum about 0.04: rays start at the body edge) |
| 16 | distance to goal / arena diagonal (10 sqrt 2), in [0, 1] |
| 17, 18 | sin, cos of goal bearing in the robot frame |
| 19 | forward speed / 1.0 m/s, clipped to [-1, 1] |
| 20 | yaw rate / 6.667 rad/s, clipped to [-1, 1] |
| 21, 22 | previous action (left, right); zeros after reset |

**Reward** per control step: `1.0 * (previous goal distance - current)`, `- 0.01`,
`- 10.0` on collision, `+ 10.0` on success. Rationale: a goal-reaching episode gains about
8 to 9 m of progress, so its return should be clearly positive. **The oracle return is an
estimate (about +14 for ~340 steps), not measured**, because there is no oracle yet. Measured
collision episode: straight-ahead drive on level seed 1826701614 hit a wall after 104 steps,
return -7.73.

**Termination**: `terminated` on success or any wall contact (checked after every physics
substep; the step ends early on contact). `truncated` only when not terminated and steps
reach 900. A collision on the same step as reaching the goal counts as a collision.

**Seeding**: `reset(seed, options)` calls `super().reset`; level seed is
`options["level_seed"]` or `int(np_random.integers(0, 2**31 - 1))`. One `World` is reused;
`World.load` rebuilds the scene with `resetSimulation` (no reconnect). `info` has
`level_seed, success, collided, distance_to_goal, episode_steps` on `reset` and `step`.

**The A1 seam**: `SynthaxEnv._actuate(speed, yaw_rate)` is the only place a command reaches
physics. It is called once per physics substep (8 times per `step`), because `drive()` must be
re-applied each step and force-based commands must be too. Today it calls `World.drive()`.

**Grid and solvability** (`engine/grid.py`, `engine/levels.py`)

- Cell size 0.1 m. Walls inflated by 0.30 m = robot circumscribed radius 0.25 (hypot(0.2, 0.15))
  + `SAFETY_MARGIN` 0.05. The margin is my choice; the prompt said "about 0.25 plus a margin".
- A*: 8-connected, no diagonal moves when either side cell is blocked (no corner cutting).
- `generate_level(..., ensure_solvable=True)`: first draw is identical to the Phase 1 generator;
  if no route, redraw from the same `rng`, up to `MAX_SOLVABLE_REDRAWS = 100`, then `ValueError`
  ("reduce n_obstacles or enlarge arena_size"). `UserWarning` if fewer obstacles were placed
  than requested (only for the returned level).
- `tests/layout_hashes.json` holds SHA-256 prefixes of `repr(generate_level(s))` for seeds 0 to
  99, **recorded from the Phase 1 code before it was changed**. Changing `SAFETY_MARGIN` or
  `GRID_RESOLUTION` can make some of these seeds unsolvable and change them; if the hash test
  then fails, that is why. Do not re-record without deciding it is acceptable.

## Measured numbers

Machine: HP Victus 15-fb0xxx, Ryzen 5 5600H, 16 GB, Windows 11, Python 3.11.18, pybullet 3.25
(conda-forge), gymnasium 1.3.0, numpy 2.4.6.

| Measurement | Value |
| --- | --- |
| Tests | 32 pass in about 7.5 s (12 engine, 11 solvability, 9 env) |
| `check_env` | passes with warnings as errors (via `gym.make`; see below) |
| Physics only / with 16-beam ray each step | 39,261 / 9,542 steps/s |
| `SynthaxEnv`, random actions | 3,106 env steps/s = 24,847 physics steps/s |
| Env stepping only, resets excluded | 3,114 env steps/s; a reset takes about 12 ms (4% of time) |
| Level generation plus route check | about 13 ms per level |
| Unsolvable before `ensure_solvable`, seeds 0 to 999, defaults | 0 of 1000 on this grid |
| Unsolvable raw, seeds 0 to 199 | 10 m/12 obstacles 4; 10 m/20 obstacles 66; 6 m/6 obstacles 39; 6 m/12 obstacles 50; 4 m arenas 0 |
| `ensure_solvable` failures (ValueError), same sweep | 0 |
| Fewer obstacles than requested, same sweep (of 200) | 10 m/20: 1; 6 m/6: 57; 6 m/12: 200; 4 m: 200 |
| Mass effect today (kinematic `drive`), 1 s at 1 m/s | 1 kg and 10 kg both 0.98556 m |
| Friction effect today | 0.05: 0.99878 m; 0.8: 0.98556 m (1.3%) |

The mass and friction rows confirm the audit finding on this machine (the audit quoted 0.96947 m;
the difference is likely PyBullet version or arena). **Oracle success rate: not measured.**

## Commands

Python for this project is the conda env (PyBullet has no Windows wheel and the local MSVC
lacks the Windows SDK, so `pip install -e ".[dev]"` fails here):

```bash
PY=/c/Users/mukhe/AppData/Roaming/mamba/envs/.conda/python.exe
$PY -m pytest -q
$PY scripts/benchmark.py --steps 20000 --env-steps 3000
```

Rebuild the env: `.tools/Library/bin/micromamba.exe create -y -n .conda -c conda-forge python=3.11
pybullet gymnasium numpy pytest`, then `$PY -m pip install -e . --no-deps`. (`.tools/` is the
git-ignored micromamba download; the env lives outside the repo, in `%APPDATA%\mamba\envs\.conda`.)
`.venv/` in the repo is empty and unused.

## Known issues

- **`check_env` and the spec**: `check_env(SynthaxEnv())` on a directly built env warns that it
  cannot test render modes without a spec. Through `gym.make("Synthax-v0")` it is clean.
- **Rear LiDAR duplicate**: `World.raycast` uses `linspace(-fov/2, fov/2, n)`, so with a 360 degree
  fov the first and last beams both point backwards (existing Phase 1 behaviour, left alone).
- **Route is not the same as drivable**: the grid proves a route exists for a 0.30 m clearance. Some
  routes pass through 0.6 m gaps. The oracle may need a larger `SAFETY_MARGIN` (see hash-test note).
- **Kinematic drive pushes into walls**: `resetBaseVelocity` each step holds the commanded speed
  against a wall until termination. With force-based actuation, contact behaviour will change.
- **Level seeds drawn by the env cover 0 to 2^31 - 2**, so can overlap the reserved ranges in
  `docs/seeds.md` by chance. Use `options["level_seed"]` for a strict split.
- **No guard on `step()` after an episode has ended.**
- **CI untested on GitHub**; PyBullet may compile slowly on Python 3.12.
- **Line endings**: git warns about LF to CRLF on every commit (Windows `autocrlf`). Harmless.
- `docs/PROGRESS.md` did not exist although the prompt says to read it; I created it.

## Next step (exact)

1. Run `pytest` (expect 32 passed).
2. **A1**: add frozen `RobotParams(mass, lateral_friction)` (defaults from `ROBOT_MASS = 1.0`,
   `ROBOT_FRICTION = 0.8` in `engine/world.py`), `World.load(level, robot=RobotParams())`, and a
   force/torque command method that tracks speed and yaw rate without `resetBaseVelocity` and
   re-applies each physics step. Keep `drive()`. Then change only the body of
   `SynthaxEnv._actuate` to use it. Add acceptance tests (mass 1 vs 5 kg changes time to 90% of
   speed by at least 20%; friction 0.8 vs 0.05 changes a response by at least 10%; stability for
   mass 0.2 to 5 kg and friction 0.1 to 1.5: 100 random episodes, no NaN, no escape, tilt under
   5 degrees). Re-check that the 9 env tests still pass, especially the wall-collision one.
3. **A4**: `src/synthax/oracle/` using `engine.grid.occupancy_grid` / `find_path`, pure pursuit
   (lookahead about 0.6 m); `OraclePolicy` reads `env.unwrapped.level` and
   `env.unwrapped.world.robot_pose()`. Add the oracle test to `tests/test_env.py`.
4. **A5**: `scripts/solvability_report.py` on held-out seeds 10000 to 10999, exit non-zero below
   99%, output `docs/solvability.md`. Tune on seeds 0 to 999 only. Record the measured oracle
   return to replace my estimate in the reward rationale above.
5. Re-run `scripts/benchmark.py` (force-based actuation will change throughput), tick ROADMAP
   Phase 2, update `docs/PROGRESS.md` and this file.

Owner decisions still open: keep the differential-drive reference robot; approve or edit the D/R/E
definitions in `docs/evaluation.md`. Neither blocks A1, A4 or A5.
