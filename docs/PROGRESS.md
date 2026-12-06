# Progress log

Newest first. Details of decisions and numbers are in `docs/HANDOFF.md`.

## 2026-12-06, Phases 6 to 8 (scene platform, junction, live app, goal learner, drone)

Done:

- Phases 6 and 7 (scene platform; junction, Stages 7A and 7B): see the entries of 2026-11-21 and 2026-11-22.
- Live app: desktop window, Car bot, Custom maps, Train a bot, Learning journey, models, evaluation, compare.
- Goal-only learner, one training seed each, 200 held-out seeds 60000 to 60199: Narrow gap 100% (Wilson 0.98 to
  1.00) against the path follower 77.5%, random 0%, do-nothing 0%; junction with traffic 52.5% (0.46 to 0.59), 6.5%
  collisions, 41% timeouts, against the oracle 100%. A one-map result, not a general driver.
- Drone: scripted autopilot 100 of 100 on each of three scenes (seeds 60000 to 60099); random crashes 100 of 100.

Not done: a learned drone, a learner that generalises across maps, multi-learner training, Stage 7C.

## 2026-12-05, Phase 5, Stages T and E (result)

Done:

- Model A (fixed) against Model B (randomized), 5 training seeds each, worlds D, R, E and HRP;
  `docs/report.md`, git tag `phase5-results`.
- Success in HRP: Model B 67.9% against Model A 77.0% (5 vs 5 training seeds); B is not
  significantly better than A at the 0.05 level (one-sided exact permutation p = 0.9524,
  difference -9.0%, bootstrap 95% interval -17.6% to +0.9%, Cliff's delta -0.60).

Not met: **Success criterion 3 is not met.**

## 2026-11-22, Phase 7, Stages 7A and 7B (junction)

Done:

- 7A: `CarVehicle`, `generate_junction` (path kind `route`), traffic bots, `JunctionOracle` and
  `scripts/run_junction_oracle.py`. Oracle on level seeds 40000 to 40099 in world D: 300 of 300
  successes at traffic levels 0 to 2 and 100 of 100 at level 3; no collisions, no timeouts.
- 7B: `JunctionEnv` (`Synthax-Junction-v0`), `scripts/train_junction.py`,
  `scripts/evaluate_junction.py`, `docs/junction.md`. Full suite 523 passed, 1 skipped.
- Pedestrians skipped by the owner's decision.

Not done: Stage 7C (train `car_a_v1` and evaluate it), which needs Phase 5 finished. See
`docs/PHASE7_STATUS.md`.

## 2026-11-21, Phase 6 (scene platform)

Done:

- 6A: scene format, strict loader, canonical hash, level converter, CLI, three example scenes.
- 6B: vehicle interface, `SceneWorld` and `SceneEnv` (`Synthax-Scene-v0`); parity with `SynthaxEnv`
  exactly equal in the checked worlds and seeds.
- 6C: scripted and policy actors, `SceneOracle`, traces, `scripts/scene_demo.py`.
- Full suite 454 passed, 1 skipped.

Not done: registering `Synthax-Scene-v0` in `src/synthax/__init__.py` (waits for Phase 5 Stage E).
See `docs/PHASE6_STATUS.md`.

## 2026-11-21, Phase 5, Stage S (pipeline)

Done:

- Evaluation definitions approved and recorded (`docs/evaluation.md`); level seeds 30000 to 30999
  reserved for the final evaluation (`docs/seeds.md`).
- Opt-in hidden effects for the HRP world (wind, motor vibration), off by default; golden and
  layout-hash tests unchanged.
- `synthax.eval` (worlds, Wilson interval, Reality Gap Score, Extrapolation AUC, exact permutation
  test, bootstrap interval, Cliff's delta, report rendering), torch-free.
- Scripts: `evaluate_worlds.py`, `run_phase5_training.py`, `phase5_report.py`; `solvability_report.py
  --params hrp`. 125 tests pass, 1 skipped (scipy cross-check).
- HRP strengths fixed at the starting values: oracle 1000 / 1000 on levels 0 to 999, median steps
  286 to 325.5.
- Smoke runs: `smoke_b` (200,704 steps, randomization on, 45% validation in its own world); dry run
  of `evaluate_worlds.py` on `model_a_v4` (420 s for 6,000 episodes; D 79.5%, HRP 78.7%).

Not done: training the nine models (Stage T) and the final evaluation and report (Stage E).

## 2026-11-20, Phase 4B (Model A finished)

Done:

- `train.py` options `--lr-schedule constant|linear`, `--learning-rate`, `--net-arch`, `--ent-coef`
  (with a test; 103 tests pass), documented in the README.
- Two more configurations, validation on all 100 levels every 250,000 steps, logged in
  `docs/training_log.md`: `model_a_v4` (`model_a_v3` plus a linear learning-rate decay, 3,049 s): best
  84 / 100 at 4,250,000 steps; `model_a_v5` (plus `[128, 128]`, 3,048 s): best 82 / 100.
- Final Model A: `model_a_v4` `best_model.zip`, chosen before the held-out run. Held-out success
  808 / 1000 = 80.8% (Wilson 95%: 78.2% to 83.1%), 154 collisions, 38 timeouts (`docs/model_a.md`).
- Model B budget: 5,000,000 steps.

Not met: the 90% goal. Model A is accepted at 80.8% by the owner's decision.

## 2026-11-18, Phase 4, Stage O (Model A)

Done:

- Three configurations, seed 0, 8 environments, all logged in `docs/training_log.md`:
  `model_a_v1` (starting configuration, 2,002,944 steps, 1,213 s): best validation 78%;
  `model_a_v2` (5,001,216 steps, 2,709 s): best 78%, plateau near 70%;
  `model_a_v3` (5,001,216 steps plus reward normalisation through `VecNormalize`, 2,716 s): best 88%
  on 50 levels, 84 / 100 on validation levels 20000 to 20099 (Wilson 95%: 75.6% to 89.9%).
- `train.py --vec-normalize` and `evaluate_policy.py --vecnormalize`, with a test; 102 tests pass.

Not done: the 90% target was not reached within the 3-configuration budget, so the held-out
evaluation (seeds 10000 to 10999) and `docs/model_a.md` were not produced. The owner decides the next step.

## 2026-11-18, Phase 4, Stage S (pipeline)

Done:

- `scripts/evaluate_policy.py`: deterministic policy over a level-seed range, counts, Wilson 95% interval,
  oracle figures from `docs/solvability.md`, Markdown and JSON reports, exit 1 below `--target` (0.90).
- `scripts/train.py`: PPO with `SubprocVecEnv`, run folder with `config.json`, TensorBoard (including
  success and collision rate), checkpoints, validation on levels 20000 to 20049, `best_model.zip`,
  `model.zip`, `--resume`, `--randomization on`.
- `tests/test_training.py`: 7 tests, skipped without torch or Stable-Baselines3; 101 tests pass.
- `tensorboard` in the `train` extra; README "Train Model A"; validation seeds in `docs/seeds.md`;
  `docs/training_log.md`.
- Sanity run, 200,704 steps, 8 environments: validation success 0% to 36% (rising), about 2,600 to
  3,000 steps/s while training, 287 s wall-clock with nine validation passes. No tuning, no held-out run.

Not done: the 2,000,000-step Model A run and the held-out evaluation (Stage O).

## 2026-11-09, Phase 3 (second stage)

Done (not committed):

- `gymnasium>=1.0` in `pyproject.toml` (the environment uses `np_random_seed`, Gymnasium 1.x only).
- Validity guard (`src/synthax/randomization/guard.py`): analytic rules and an optional physics
  probe; `ParamSampler.sample_valid` redraws, logs and counts rejections (`info["param_rejections"]`).
- Delay line and backlash (`src/synthax/actuators/`), applied in `SynthaxEnv.step`. The Phase 2
  golden hashes still match.
- `scripts/solvability_report.py --params nominal|randomized --obstacles N`; oracle on held-out seeds
  10000 to 10999: 100.0% (nominal, 6 obstacles), 100.0% (nominal, 12), 100.0% (randomized, k = 1, 6).
- `scripts/corner_sweep.py`: 256 corners and 1000 random draws, all probed: 0 NaN, 0 rejected,
  maximum tilt 0.26 degrees.
- Benchmark: 2,452 env steps/s with randomization off, 2,348 on.
- Tests: 93 pass (77 earlier, 15 guard and actuator, 1 report exit code).

## 2026-11-09, Phase 3, first stage

Done:

- Phase 2 golden file (`tests/golden_phase2.json`, seeds 0 to 4, 300 steps each), recorded before
  any change. Randomization off still matches it.
- Registry and sampler (`src/synthax/randomization/`): seven entries, each with a nominal value,
  training range, hard limits and `range_at(k)`. `DomainParams`, `ParamSampler`, `RandomizationConfig`.
- Environment: `EnvConfig.randomization`, `reset(options={"params": ...})`, `info["domain_params"]`
  and `info["param_rejections"]`. Separate level, parameter and noise streams (`docs/seeds.md`).
- Mass and friction reach the physics through `RobotParams`; the real wheel radius changes the speed
  while the action mapping and observation scaling stay nominal.
- LiDAR noise and dropout (`src/synthax/sensors/lidar.py`), applied to the observation only.
- Tests: 77 pass (41 earlier, 5 golden, 31 randomization).

Not done (second stage): validity guard, delay and backlash models, oracle report options,
benchmark with randomization, corner sweep.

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
