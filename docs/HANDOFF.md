# Handoff: Phase 2, updated 2026-11-08

Branch `phase-2-env`. The first part (A2, A3, A6, A7, B1 to B3) was done by Sonnet 5.5; the
skipped items A1, A4 and A5 were then done by Opus 5.5. **Phase 2 is complete.** Nothing is
pushed; there is no PR.

## Done

| Item | Commit | What |
| --- | --- | --- |
| Setup | `41bd343` | Moved `NEXT_STAGE_PROMPT.md` into `docs/`; `.tools/` is git-ignored |
| A3 | `b543d1c` | `engine/grid.py` (occupancy grid, A*), `ensure_solvable`, obstacle warning, hash regression |
| A2 | `e8fafc3` | `env/` package, `SynthaxEnv`, `EnvConfig`, `Synthax-v0`, `World.robot_velocity()` |
| A6 tests | `dcf7449` | `tests/test_env.py`, `tests/test_solvability.py` |
| A6 bench | `49ab067` | `scripts/benchmark.py` env steps/s and physics steps/s |
| A7 | `1a11f73` | README, ROADMAP, `docs/PROGRESS.md` |
| B1 | `289d91f` | `.github/workflows/ci.yml` (**not run on GitHub**; YAML parsed locally only) |
| B2, B3 | `8b76a52` | `docs/seeds.md`; `docs/evaluation.md` headed DRAFT, no evaluation code |
| A1 | `e1b9f0f` | `RobotParams`, `World.load(level, robot)`, `World.drive_force`, env uses it; `tests/test_actuation.py` (6 tests) |
| A4 | `55de37b` | `src/synthax/oracle/` (`plan_path`, `OraclePolicy`); oracle test in `tests/test_env.py` (3 seeds) |
| A5 | `390aead` | `scripts/solvability_report.py`, `docs/solvability.md` |
| Docs | the commit adding this version of the file | benchmarks entry, ROADMAP, README status, PROGRESS, this file |

Nothing is BLOCKED or stubbed. No item failed three times.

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
`- 10.0` on collision, `+ 10.0` on success. **Measured** (force actuation): oracle return
+15.05 on average over the 1000 held-out episodes (median 291 steps); straight-ahead drive on
level seed 1826701614 hits a wall after 105 steps, return -7.76.

**Termination**: `terminated` on success or any wall contact (checked after every physics
substep; the step ends early on contact). `truncated` only when not terminated and steps
reach 900. A collision on the same step as reaching the goal counts as a collision.

**Seeding**: `reset(seed, options)` calls `super().reset`; level seed is
`options["level_seed"]` or `int(np_random.integers(0, 2**31 - 1))`. One `World` is reused;
`World.load` rebuilds the scene with `resetSimulation` (no reconnect). `info` has
`level_seed, success, collided, distance_to_goal, episode_steps` on `reset` and `step`.

**Force-based actuation (A1)**, `src/synthax/engine/world.py`

- `RobotParams(mass=1.0, lateral_friction=0.8)`, frozen, rejects mass <= 0 or friction < 0.
  `World.load(level, robot=RobotParams())`; `World.reset()` keeps the params. The env does not
  take `RobotParams` yet (Phase 3 sampler will decide how: `EnvConfig` field or `reset` option).
- **The ground is now frictionless** and `drive_force` models the tyres. Reason: the robot is a
  box sliding on the ground, and Bullet friction is isotropic, so a force-driven box drags its
  belly. Friction would fight forward motion at `mu m g` (effective mu 0.4 = 0.8 x ground 0.5)
  and a fixed-gain controller could not hold the commanded speed; 5 kg at mu 1.5 would barely
  move. This is cheap to reverse: it is one `changeDynamics` call and one method.
- `drive_force(speed, turn_rate)`, called once per physics step (from `SynthaxEnv._actuate`):
  forward force `SPEED_GAIN * error` (10 N per m/s) capped at `MAX_DRIVE_FORCE` 10 N; a sideways
  force that cancels side-slip (`-m v_side / dt`); forward and sideways together scaled into the
  friction circle `lateral_friction * mass * g`; yaw torque `YAW_GAIN * error` (0.5 N m per rad/s)
  capped at `min(10 N, grip) * HALF_TRACK` (0.15 m). Gains are fixed, so the controller does not
  know the mass. Simplification: the torque has its own grip cap and does not share the friction
  circle with the forces.
- `lateral_friction` also applies to robot-wall contacts (Bullet multiplies it by the wall's 0.5).
- `drive()` is unchanged in code and documented as kinematic (ignores mass and friction). Its
  result changed slightly because the ground friction is gone (not re-measured; the 1 m test
  still passes with its 0.1 m tolerance).

**Oracle (A4)**, `src/synthax/oracle/policy.py`

- `plan_path(level)`: tries wall inflations 0.50, 0.40, 0.30 m and uses the widest with a route
  (0.30 equals the generator's, so a solvable level always gets a route). Path is the A* cells
  with the exact start and goal at the ends, line-of-sight shortcut on the same grid, then points
  every 5 cm.
- `OraclePolicy(env, lookahead=0.6, slowdown=0.5)`: replans when `env.unwrapped.level` changes
  (identity check, so every `reset` replans). Tracks progress monotonically along the path
  (search window 1 m ahead). Pure pursuit: curvature `2 sin(alpha) / distance`, speed
  `1.0 / (1 + 0.5 |curvature|)`, turn on the spot at half max yaw rate when the target is more
  than 90 degrees off. Wheel speeds are scaled together when saturated, keeping the curvature.
  Returns zeros if there is no route.
- **No tuning was needed**: the first version solved 1000 of 1000 development seeds 0 to 999,
  then 1000 of 1000 held-out seeds. The held-out seeds were run once, after development.

**Grid and solvability** (`engine/grid.py`, `engine/levels.py`), unchanged from the first part

- Cell size 0.1 m. Walls inflated by 0.30 m = robot circumscribed radius 0.25 + `SAFETY_MARGIN` 0.05.
- A*: 8-connected, no corner cutting.
- `generate_level(..., ensure_solvable=True)`: first draw identical to Phase 1; redraws from the
  same `rng` up to 100 times, then `ValueError`. `UserWarning` if fewer obstacles were placed.
- `tests/layout_hashes.json` holds hashes for seeds 0 to 99, recorded from the Phase 1 code. Do not
  re-record without deciding it is acceptable.

## Measured numbers

Machine: HP Victus 15-fb0xxx, Ryzen 5 5600H, 16 GB, Windows 11, Python 3.11.18, pybullet 3.2.5
(conda-forge), gymnasium 1.3.0, numpy 2.4.6.

| Measurement | Value |
| --- | --- |
| Tests | 41 pass in about 17 s (12 engine, 11 solvability, 12 env, 6 actuation); the stability sweep alone takes about 8 s |
| `check_env` | passes with warnings as errors (via `gym.make`) |
| **Oracle, held-out seeds 10000 to 10999** | **1000 / 1000 = 100.0%**, 0 collisions, 0 timeouts, 0 no-route; median 291 steps (9.7 s); 159 s wall-clock |
| Oracle, development seeds 0 to 999 | 1000 / 1000, median 286 steps, 154 s |
| Time to 90% of 1 m/s, friction 0.8 | 1 kg 0.237 s; 5 kg 1.300 s (5.5x; threshold 1.2x); 0.2 kg 0.117 s |
| Stopping distance from 1 m/s, 1 kg | friction 0.8: 0.098 m; 0.05: 0.918 m (9.4x; threshold 1.1x) |
| Mean side-slip, 1 m/s at 3 rad/s, 1 kg | friction 0.8: 0.012 m/s; 0.05: 0.31 m/s |
| Stability sweep, 100 episodes, mass 0.2 to 5, friction 0.1 to 1.5 | no NaN, no escape, max tilt 0.36 degrees, 79 of 100 episodes pushed against a wall |
| `SynthaxEnv`, random actions | 2,662 env steps/s = 21,292 physics steps/s (was 3,106 with kinematic drive) |
| Physics only / with 16-beam ray each step (kinematic) | 36,901 / 9,132 steps/s |

## Commands

Python for this project is the conda env (PyBullet has no Windows wheel and the local MSVC
lacks the Windows SDK, so `pip install -e ".[dev]"` fails here):

```bash
PY=/c/Users/mukhe/AppData/Roaming/mamba/envs/.conda/python.exe
$PY -m pytest -q
$PY scripts/benchmark.py --steps 20000 --env-steps 3000
$PY scripts/solvability_report.py --seeds 1000 --start-seed 10000 --out docs/solvability.md
```

Rebuild the env: `.tools/Library/bin/micromamba.exe create -y -n .conda -c conda-forge python=3.11
pybullet gymnasium numpy pytest`, then `$PY -m pip install -e . --no-deps`. (`.tools/` is the
git-ignored micromamba download; the env lives outside the repo, in `%APPDATA%\mamba\envs\.conda`.)
`.venv/` in the repo is empty and unused.

## Known issues

- **The 99% gate does not discriminate at default settings**: 100% on both seed ranges. Default
  levels (6 obstacles, 10 m) are easy. The report's exit-1 branch has not been exercised.
- **Oracle not tested under non-default `RobotParams`**. Phase 3 will need that if the oracle
  is used to check randomized episodes (low friction makes the robot drift in turns).
- **Stability sweep uses held commands**, not a fresh random action each control step: 6 random
  commands held 1 s each, then 4 s full speed ahead. Per-step random actions cancel out; in a
  first try none of 100 episodes touched a wall, so the sweep tested nothing. The test now
  asserts that at least 50 episodes touch a wall.
- **Robot pushes into walls** with up to 10 N in force mode. Collisions end episodes, so this only
  matters outside the env.
- **`check_env` and the spec**: a directly built `SynthaxEnv()` warns about render modes without a
  spec; through `gym.make("Synthax-v0")` it is clean.
- **Rear LiDAR duplicate**: with a 360 degree fov the first and last beams both point backwards
  (Phase 1 behaviour, left alone).
- **Env level seeds cover 0 to 2^31 - 2**, so they can overlap the reserved ranges in
  `docs/seeds.md`. Use `options["level_seed"]` for a strict split.
- **No guard on `step()` after an episode has ended.**
- **CI untested on GitHub**; PyBullet may compile slowly on Python 3.12.
- **Line endings**: git warns about LF to CRLF on every commit (Windows `autocrlf`). Harmless.

## Next step (exact)

1. Run `pytest` (expect 41 passed).
2. Owner decisions, still open: keep the differential-drive reference robot; approve or edit the
   D/R/E definitions in `docs/evaluation.md`; accept the frictionless-ground tyre model above.
3. Push `phase-2-env` and check that CI runs on GitHub (B1 is unverified), then open a PR to `main`.
4. Phase 3: parameter registry and sampler. `RobotParams` is the physical entry point; decide how
   the env receives it per episode and record it in `info`. Consider denser levels for the
   oracle gate so it measures something.
