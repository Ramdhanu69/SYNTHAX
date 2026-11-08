# Claude Code prompt: SYNTHAX Phase 2

Open Claude Code in the repository root and paste everything below the line.

---

You are continuing Project SYNTHAX, a headless physics engine (a Python library, not a
web app) for testing how robust Reinforcement Learning agents are when the world
changes. Phase 1 (engine core) is finished. Your job is Phase 2: a Gymnasium
environment, a scripted oracle that proves the levels are solvable, and the fixes
that make this possible.

## Start here

1. Read `ROADMAP.md`, `SYNOPSIS.md`, `README.md`, `docs/PROGRESS.md`,
   `docs/benchmarks.md`, `src/synthax/engine/*.py` and `tests/test_engine.py`.
2. Create a virtual environment, run `pip install -e ".[dev]"`, then `pytest`.
   Expect 12 passing tests. Do not change anything until this works.
3. Create the branch `phase-2-env`. Commit in small steps. Run `pytest` before every
   commit. Do not push to `main`.

## Ground rules

- No web server, GUI, rendering or visualization code. No torch or Stable-Baselines3
  imports inside `src/synthax` (they stay in the optional `train` extra).
- Python 3.10 or newer. Type hints everywhere. Match the existing style: module
  docstrings, `from __future__ import annotations`, frozen dataclasses for plain data.
- Determinism is a hard requirement. Every random draw comes from a seeded
  `numpy.random.Generator`. No global RNG. The same seed and the same actions must give
  the same trajectory.
- The existing 12 tests must keep passing. If one must change, say why in the commit
  message.
- Never mark a success criterion as met unless a test or script measures it. Put
  measured numbers in the docs, with the machine they came from.
- If this prompt disagrees with the code, trust the code and report the difference.
- If a decision is cheap to reverse, decide it and record it in your final report. If it
  would change `SYNOPSIS.md` or a success criterion, stop and ask me.

## Findings from the Phase 1 audit (verify them yourself first)

- `World.drive()` calls `resetBaseVelocity` on every step. As a result, robot mass has no
  effect on motion: the displacement after 1 s at 1 m/s is identical for 1 kg and 10 kg
  (0.96947 m), and friction changes it only between 0.957 and 0.983 m. Domain
  randomization of mass and friction would do nothing.
- `generate_level` never checks that a route exists. With defaults (10 m arena, 6
  obstacles), a coarse grid check found a route for all of seeds 0 to 999. With 12
  obstacles, 2.4% of levels had none; with 20, 33.6%; with a 6 m arena and 6 obstacles,
  20.8%. In small arenas it also places fewer obstacles than requested without saying so.
- The robot (half extents 0.2 x 0.15 x 0.05 m) stayed flat and finite under 100 episodes
  of random driving. Re-check this after you change the actuation.

## Part A: build Phase 2 (in this order)

### A1. Make physical parameters matter

- Add a frozen dataclass `RobotParams` (at least `mass` and `lateral_friction`,
  defaulting to the current constants). Let `World.load(level, robot=RobotParams())`
  accept it. Phase 3 will sample it.
- Add a force-based command method on `World` that tracks a commanded forward speed and
  yaw rate using forces and torques, saturating at a maximum force and torque. It must
  not use `resetBaseVelocity`. Note that `applyExternalForce` is cleared by every
  `stepSimulation`, so it has to be re-applied each physics step. Keep `drive()` as it is
  and document it as the kinematic mode that ignores mass.
- Acceptance tests: with identical commands, mass 1 kg versus 5 kg changes the time to
  reach 90% of a target speed by at least 20%, and friction 0.8 versus 0.05 changes at
  least one measured response (for example sideways drift in a turn, or stopping
  distance) by at least 10%. If these thresholds turn out to be physically infeasible,
  choose and justify other thresholds. A zero effect is a failure.
- Stability: for mass 0.2 to 5 kg and friction 0.1 to 1.5, 100 random-action episodes
  produce no NaN, no escape from the arena, and a tilt under 5 degrees. These ranges are
  the proposed starting bounds for Phase 3.

### A2. The Gymnasium environment

Create `src/synthax/env/` with `SynthaxEnv(gymnasium.Env)` and a frozen `EnvConfig`.
Register it as `Synthax-v0` in `synthax/__init__.py`, with a lazy entry point.

- **Time.** Physics at 240 Hz, control at 30 Hz (8 physics steps per environment step).
  Validate that the ratio is a whole number. Episode limit 30 s of simulated time.
- **Action.** `Box(-1, 1, shape=(2,))`: normalized left and right wheel speeds. Convert
  with differential-drive kinematics using `wheel_radius=0.05` m, `track_width=0.3` m and
  a maximum wheel speed of 20 rad/s. That gives a top speed of 1.0 m/s and makes wheel
  radius a parameter Phase 3 can randomize.
- **Observation.** A flat float32 `Box`: normalized LiDAR distances (default 16 beams,
  6 m range), distance to goal divided by the arena diagonal, the bearing to the goal as
  sine and cosine in the robot frame, forward speed and yaw rate divided by their maxima,
  and the previous action. Document the layout in the class docstring.
- **Reward.** Progress toward the goal (previous distance minus current distance), minus
  a small per-step time penalty, minus a collision penalty, plus a goal bonus. Put all
  weights in `EnvConfig`. Choose them so an oracle episode has a clearly positive return
  and a collision episode a clearly negative one, and record the values.
- **Termination.** `terminated` on reaching the goal (within 0.4 m) or on a collision.
  `truncated` on the time limit. `info` carries `level_seed`, `success`, `collided`,
  `distance_to_goal` and `episode_steps`.
- **Seeding.** `reset(seed=..., options=...)` follows the Gymnasium contract. The level
  seed comes from `options["level_seed"]` if given, otherwise from `self.np_random`. The
  same environment seed must give the same sequence of levels. Reuse one `World` across
  episodes; do not reconnect to PyBullet on every reset. `close()` closes it.
- `gymnasium.utils.env_checker.check_env` must pass with no warnings.

### A3. Guarantee solvability

- Put grid utilities in `src/synthax/engine/` (an occupancy grid from a `Level`,
  inflated by the robot's circumscribed radius of about 0.25 m plus a margin, and a path
  search). The generator and the oracle must share them.
- Add `ensure_solvable: bool = True` to `generate_level`. When it is on, redraw the level
  from the same seeded generator until a route exists, so a seed still maps to exactly one
  level. After a bounded number of attempts, raise `ValueError` with a message that says
  to reduce the obstacles or enlarge the arena.
- Warn with `warnings.warn` when fewer obstacles than requested were placed.
- Where the old generator already produced a solvable level, keep the level unchanged.
  Add a regression test that stores the layout hash for seeds 0 to 99.

### A4. The oracle

Create `src/synthax/oracle/`: an A* path planner on the shared grid (8-connected, with
path smoothing if needed) and a pure-pursuit controller (lookahead around 0.6 m, slowing
for sharp turns). `OraclePolicy` reads privileged state from `env.unwrapped` (the level
and the true pose) and returns a normalized wheel action, so it runs through the same
`step()` interface as a learned agent and through the real force-based physics.

### A5. Solvability report

Write `scripts/solvability_report.py --seeds N --start-seed S --out docs/solvability.md`.
Use development seeds 0 to 999 while building and **held-out seeds 10000 to 10999** for
the reported number, so the oracle is not tuned on the test seeds. Report: levels
tested, share with a planned route, share the oracle solved in physics, a failure
breakdown (collision, timeout, no route), median steps to the goal, wall-clock time, the
machine, and the package versions. Exit with a non-zero status if the oracle success is
below 99%. If it is below, fix the cause (planner clearance, controller gains, generator).
Do not lower the threshold.

### A6. Tests and benchmark

- `tests/test_env.py`: `check_env`; identical seed and actions give identical
  observations and rewards; `options["level_seed"]` is honored; driving into a wall
  gives `terminated` with `success` false; zero actions run to `truncated`; observations
  stay inside the declared space; the oracle reaches the goal on fixed seeds.
- `tests/test_solvability.py`: dense settings (12 and 20 obstacles, small arenas) always
  yield a level with a route when `ensure_solvable` is on.
- Extend `scripts/benchmark.py` with environment steps per second, and also physics steps
  per second (environment steps times 8), because the success criterion counts physics
  steps. Append a dated entry to `docs/benchmarks.md` with the machine described.

### A7. Documentation

Update `ROADMAP.md` (tick the finished items and add a status line for Phase 2), `README.md`
(a short environment example that runs), and `docs/PROGRESS.md`.

## Part B: Phase 0 leftovers (only after Part A passes)

- **B1.** `.github/workflows/ci.yml`: install with `pip install -e ".[dev]"` and run
  `pytest` on Python 3.10 and 3.12, with pip caching. Allow time for PyBullet to compile.
- **B2.** `docs/seeds.md`: the seed convention. Level seed, environment seed and training
  seed are different things. Development seeds are 0 to 999, held-out test seeds start at
  10000, and evaluation seeds start at 100000.
- **B3.** `docs/evaluation.md`, headed **DRAFT: awaiting owner approval**. The source
  proposal never defined these terms, so write the following as proposals and do not
  write any evaluation code:
  - D = Default: the nominal parameters Model A trains on.
  - R = Randomized: parameters sampled inside the training ranges, which Model B sees.
  - E = Extrapolated: parameters scaled beyond the training ranges, plus the held-out
    reality proxy (HRP) effects that are absent from the registry, such as an unmodeled
    wind force or motor vibration.
  - Reality Gap Score = (success rate in D minus success rate in HRP) divided by the
    success rate in D. Lower is better.
  - Extrapolation AUC = the area under the success-rate curve as the range scale k goes
    from 0 (nominal) to a maximum, normalized to 0 to 1. Higher is better.
  - Significance: at least 10 independent training seeds per model, a one-sided
    Mann-Whitney U test at the 0.05 level, plus a bootstrap 95% confidence interval and an
    effect size.

## Out of scope for this stage

The parameter registry and sampler, actuator delay, sensor noise and dropout, ADR,
Stable-Baselines3 training, evaluation code, URDF or wheel-level dynamics, rendering and
any web interface. Do not start them.

## Definition of done

- [ ] `pytest` passes (the old 12 plus the new ones) and `check_env` raises no warnings.
- [ ] Mass and friction measurably change motion (A1 tests).
- [ ] Oracle success on held-out seeds 10000 to 10999 is at least 99%, and
      `docs/solvability.md` shows the measured number.
- [ ] The same seed and actions reproduce the same trajectory.
- [ ] `ROADMAP.md`, `README.md` and `docs/PROGRESS.md` are updated, and benchmarks are
      recorded with the machine.

## Final report (under 300 words)

What changed, the measured numbers (oracle success, steps per second, effect of mass and
friction), anything that differed from this prompt, and the questions you need me to
answer before Phase 3. I still need to decide whether the reference robot stays a
differential-drive robot, and to approve the evaluation definitions in B3.
