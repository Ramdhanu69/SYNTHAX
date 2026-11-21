# SYNTHAX Roadmap

Eight weeks, one or two people. Each phase ends with something that runs and can be
tested. Dates are relative to the start (Week 0 = project kickoff).

## Phase 0: Definitions and setup (Week 0, about 3 days)

Goal: settle the open questions and create a working environment.

- [ ] Define D/R/E and the scores in `docs/evaluation.md` (see the open definitions in the synopsis).
- [ ] Choose the reference task: a single drone-like body or a differential-drive robot. Recommendation: start with a differential-drive robot, which is simpler and has fewer unstable modes. Move to a drone only after the engine is validated.
- [ ] Set up the Python 3.10+ environment: PyBullet, Gymnasium, NumPy, PyTorch, Stable-Baselines3, pytest.
- [ ] Set up the repository layout (below), a CI test run, and a fixed random seed convention.

**Status (2026-11-08): leftovers drafted, none closed.** `docs/seeds.md` (seed convention) is written. `docs/evaluation.md` is a DRAFT awaiting owner approval. `.github/workflows/ci.yml` is written but has not yet run on GitHub. The reference-robot choice (differential drive) is still the owner's decision.

**Exit:** `pytest` runs and the environment installs cleanly on a fresh machine.

## Phase 1: Engine core (Weeks 1-2)

Goal: a headless PyBullet world that can be stepped deterministically.

**Status (2026-11-02): code and tests complete. 12 tests pass. Throughput recorded.**

- [x] Wrap PyBullet's `DIRECT` (headless) connection in a `World` class with explicit start, step and reset. (`src/synthax/engine/world.py`)
- [x] Load the ground plane, walls and the robot body. *Deviation:* the robot is a primitive box driven by commanded planar velocity, not a wheeled URDF. Wheel and motor dynamics move to Phase 3 with the actuator model.
- [x] Add a raycast sensor (LiDAR-style) with configurable beams and range.
- [x] Deterministic level generator: a seed produces the same layout every time.
- [x] Measure throughput for the reference scene. Recorded in `docs/benchmarks.md`: 49,736 steps/s physics only, 10,956 steps/s with a 16-beam raycast, on a 2-vCPU cloud sandbox. Re-checked on 2026-11-08 on a laptop (Ryzen 5 5600H): 39,261 and 9,542 steps/s; see `docs/benchmarks.md`.

**Exit:** a scripted controller drives the robot through a generated corridor, and the same seed reproduces the same trajectory. *Remaining:* the scripted-controller demo through a generated corridor (planned for Phase 2 with the oracle).

## Phase 2: Gymnasium bridge and oracle (Week 3)

Goal: a standard RL environment, and a scripted policy that proves the levels are solvable.

**Status (2026-11-08): done. 41 tests pass. The oracle solved 1000 of 1000 held-out levels (seeds 10000 to 10999) in force-based physics; see `docs/solvability.md`.**

- [x] `SynthaxEnv(gymnasium.Env)`: action space (wheel velocities), observation space (LiDAR, proprioception), reward (progress toward goal minus collision and time penalties). (`src/synthax/env/`, registered as `Synthax-v0`)
- [x] Episode termination rules: goal reached, collision, timeout.
- [x] Level generator guarantees a route on a shared occupancy grid (`ensure_solvable`). This proves a route exists, not that a robot can drive it.
- [x] Force-based actuation so mass and friction affect motion. (`World.drive_force`, `RobotParams`; the kinematic `drive()` is kept and ignores both)
- [x] Scripted oracle controller: A* on the shared grid plus pure pursuit. (`src/synthax/oracle/`)
- [x] Solvability check: the oracle must solve more than 99% of nominal levels. Measured 100.0% on held-out seeds 10000 to 10999 (`scripts/solvability_report.py`).

**Exit:** `gymnasium.utils.env_checker.check_env` passes (done, no warnings), and the solvability report is generated (done, `docs/solvability.md`).

## Phase 3: Domain randomization (Weeks 4-5)

Goal: parameters that change per episode, under explicit bounds.

**Status (2026-11-09): done, not committed.** 93 tests pass. Corner sweep: no NaN, no rejected corner. Oracle on held-out seeds 10000 to 10999: 100.0% nominal (6 and 12 obstacles) and 100.0% randomized at k = 1. See `docs/HANDOFF.md`.

- [x] Parameter registry: each entry has a name, a sampling distribution, bounds, and a unit. Physical entries: mass, friction, wheel radius. Actuator entries: command delay and backlash. Sensor entries: LiDAR noise standard deviation and dropout rate. (`src/synthax/randomization/registry.py`; each entry also has a nominal value, a training range and hard limits, and the ranges scale with `k`. *Deviation:* delay is in control steps of 33.3 ms, not ms.)
- [x] Sampler that draws one set of parameters per episode and records it in the episode info (for reproducibility). (`ParamSampler`, `info["domain_params"]`; `reset(options={"params": ...})` forces a set.)
- [x] Validity guard: reject combinations that produce unstable physics, and log the rejections. (`src/synthax/randomization/guard.py`: analytic rules plus an optional 2 s physics probe; the sampler redraws up to `max_redraws`, logs each rejection and counts them in `info["param_rejections"]`. Tested with a registry reaching 200 kg and friction 0.001; the default registry gave 0 rejections in 1000 probed draws.)
- [x] Actuator model (delay line and backlash) and sensor model (noise and dropout), applied inside the environment step. (`src/synthax/actuators/`, `src/synthax/sensors/`; order: action, delay, backlash, real wheel radius, force actuation.)

**Exit:** the same seed yields the same parameter sequence (measured: 50 episodes, `tests/test_randomization.py`), and a sweep over the registry produces no NaN states (measured: `scripts/corner_sweep.py`, 128 corners at the training range and 128 at the hard limits, each probed; 0 NaN, maximum tilt 0.26 degrees).

## Phase 4: Baseline training (Week 6)

Goal: a reference policy trained on fixed parameters.

- [x] Training script using Stable-Baselines3 PPO with fixed parameters (Model A). (`scripts/train.py`, `scripts/evaluate_policy.py`; runs of 200,000, 2,000,000 and four of 5,000,000 steps are in `docs/training_log.md`.)
- [x] Save checkpoints, logs (TensorBoard), and the config used for each run. (`runs/<name>/config.json`, `tb/`, `checkpoints/`, `best_model.zip`; checkpoints at the default 250,000 steps written in the 2,000,000- and 5,000,000-step runs; resume checked in short runs.)
- [x] Confirm Model A learns the nominal task (success rate target set in Phase 0). (Held-out success **80.8%** (808 / 1000, Wilson 95%: 78.2% to 83.1%) on seeds 10000 to 10999, below the 90% target; accepted at this figure by the owner's decision. `model_a_v4`, `docs/model_a.md`.)

**Exit:** Model A reaches its target success rate on nominal levels, with its config saved. (Target not reached: 80.8% against 90%. Config saved; Phase 4 closed by the owner's decision to accept Model A at the measured figure. Model B budget: 5,000,000 steps.)

## Phase 5: Robustness training and evaluation (Weeks 7-8)

Goal: the comparison that defines the project.

- [ ] Train Model B with domain randomization (same algorithm, same budget as Model A).
- [x] Implement the D/R/E evaluation matrix and the Reality Gap Score as defined in Phase 0. (`synthax.eval`, `scripts/evaluate_worlds.py`; definitions approved 2026-11-21 in `docs/evaluation.md`; dry run on `model_a_v4`: 6,000 episodes in 420 s.)
- [x] Build the held-out reality proxy (HRP) world: effects absent from the training registry, such as an unmodeled wind force or motor vibration. (`HiddenEffects`: wind 0.25 of the maximum drive force with a 5 s gust, command vibration std 0.15; the oracle still solves 1000 / 1000 development levels, median steps 286 to 325.5.)
- [ ] Run multiple seeds for both models and test for statistical significance.
- [ ] Generate the report card (terminal output plus a JSON and Markdown file).

**Exit:** the report shows Model B's Reality Gap Score compared with Model A's, with the test result and seed count.

## Stretch goals (after Week 8)

- ADR controller that widens ranges automatically from recent returns (scheduled for the "next iteration" in the synopsis; it can start in Phase 3 if time allows).
- Sim-to-real demonstration on a physical differential-drive robot.

## Repository layout

```
synthax/
├── pyproject.toml
├── README.md
├── ROADMAP.md
├── SYNOPSIS.md
├── docs/
│   ├── evaluation.md        # D/R/E definitions (Phase 0)
│   └── benchmarks.md        # throughput records (Phase 1)
├── src/synthax/
│   ├── engine/              # PyBullet world, level generator
│   ├── sensors/             # raycast, noise, dropout
│   ├── actuators/           # delay, backlash
│   ├── randomization/       # parameter registry, sampler, validity guard
│   ├── env/                 # Gymnasium bridge, reward, termination
│   ├── eval/                # D/R/E matrix, scores, report
│   └── cli.py
├── tests/
└── scripts/                 # training and evaluation entry points
```

## Risks to track

| Risk | Early signal | Response |
| --- | --- | --- |
| Throughput below 1,000 steps/s | Phase 1 benchmark | Reduce sensor beams, lower physics substeps, or relax the target with a recorded reason |
| Model B fails to learn | Low reward after the Phase 4 budget | Narrow the registry ranges; reduce randomization in early training |
| Metrics are not reproducible | Different results on the same seed | Pin seeds at every source of randomness; log versions |
| Scope creep | New features added before Phase 3 | Review the non-goals in the synopsis before adding anything |
