# Handoff: Phase 4 Stage S done, updated 2026-11-18

Phase 2 was done in two parts (A2, A3, A6, A7, B1 to B3 first; A1, A4, A5 after).
**Phase 2 is complete.** Nothing is pushed; there is no PR. Phase 3 is done but not committed:
see the next section. The rest of this file describes Phase 2 and is still accurate except where the
Phase 3 section says otherwise.

## Phase 4 status (updated 2026-11-18)

**Stage S (pipeline) is done.** Stage O (train Model A for 2,000,000 steps and measure it) is next.
Phase 3 is committed (`a42e81c` to `607689b`); the Phase 3 section below still says "uncommitted" and
its owner questions are answered by `PHASE4_PROMPT.md` (99% gate unchanged, physics probe off by
default, forced parameters and `k > 1` not guarded). Nothing is pushed.

### Done

| Item | Where | Commit |
| --- | --- | --- |
| B. Evaluation script | `scripts/evaluate_policy.py` | `6ae8c9b` |
| A. Training script | `scripts/train.py` | `8809167` |
| C. Tests (7, skipped without torch or Stable-Baselines3) | `tests/test_training.py` | `37cd097` |
| `tensorboard` in the `train` extra | `pyproject.toml` | `b233bf9` |
| Validation seeds 20000 to 20099 | `docs/seeds.md` | `4332754` |
| README "Train Model A" | `README.md` | `b229104` |
| Training log, sanity run entry | `docs/training_log.md` | `8592a93` |
| ROADMAP ticks (two items), PROGRESS, this section, neutral wording in the Phase 2 prompt file | `ROADMAP.md`, `docs/PROGRESS.md`, `docs/HANDOFF.md`, `docs/NEXT_STAGE_PROMPT.md` | the commits after `8592a93` |

The sanity run (`runs/sanity_200k/`, git-ignored, 200,704 steps) is done. Nothing is BLOCKED.

### Not done (Stage O)

1. The 2,000,000-step baseline with the starting configuration; watch the validation curve.
2. If validation success is below 90%: diagnose, then at most 3 configurations in total (more steps up
   to 5,000,000, `VecNormalize`, `[128, 128]`, lower learning rate), one lever at a time; log each run.
3. The held-out evaluation, once, on seeds 10000 to 10999, then `docs/model_a.md` and its JSON.
4. Tick the third ROADMAP item and the Phase 4 exit only after a measured pass.

### Decisions and values

- **Config**: `TrainConfig` in `scripts/train.py` holds every hyperparameter (the starting values in
  the prompt: 8 envs, `n_steps` 512, batch 256, 10 epochs, lr 3e-4, gamma 0.99, GAE 0.95, clip 0.2,
  entropy 0, `[64, 64]`, one torch thread, seed 0). `config.json` stores it with the `EnvConfig`, seeds,
  versions, machine, start time and `git rev-parse HEAD`.
- **CLI** has `--run-name --total-timesteps --seed --n-envs --randomization --resume --runs-dir
  --checkpoint-freq --eval-freq --eval-episodes`. The hyperparameters are **not** on the CLI.
- Steps round up to whole iterations of `n_envs * n_steps` = 4,096 (200,000 became 200,704; 2,000,000
  will become 2,002,944).
- **Seeds**: PPO seed `s` seeds torch, numpy and python; vector env `i` gets `s + i`. Training levels
  come from each environment's own generator (range 0 to 2^31 - 2, the known gap in `docs/seeds.md`).
- **Validation** is a custom callback, not Stable-Baselines3's `EvalCallback`, so the levels are fixed:
  level `20000 + i`, `i` in 0..49, `reset(seed=level, options={"level_seed": level})`, deterministic
  policy, the training `EnvConfig` (so with `--randomization on` validation is randomized too). Run every
  `--eval-freq` steps and once at the end if the last step was not evaluated. `best_model.zip` is the
  highest (success rate, then mean return); a tie keeps the earlier one. Results go to
  `validation.csv` and TensorBoard (`validation/*`). `rollout/success_rate` and `rollout/collision_rate`
  come from `info` at episode end.
- **Workers**: `SubprocVecEnv` with the spawn start method; each worker imports `synthax`. If it fails to
  start (`OSError`, `EOFError`, `RuntimeError`), the script prints a message and uses `DummyVecEnv`.
- **`--resume`**: continues from the newest `checkpoints/model_<steps>_steps.zip`; settings come from the
  saved `config.json` (only `--total-timesteps` may change; each resume is appended to `resumes`);
  reseeds with `seed + steps` because the RNG state is not restored, so a resumed run is not bit-identical
  to an uninterrupted one; the best validation score is restored from `validation.csv`. An existing run
  without `--resume`, or a checkpoint already at the target, exits with a message.
- **`train.log`** is written by the script (it copies stdout); stderr is not copied. For background
  runs, send the shell output to `/dev/null` or a scratch file, not to `train.log`.
- **Evaluation script**: `--json` writes `<out>.json` next to `--out`. Reports success, collision and
  timeout counts and rates, Wilson 95% interval, mean return over all episodes and over successes,
  median steps for successes, wall-clock, machine, versions, and the oracle's rows copied from
  `docs/solvability.md`. Exit 1 if success is below `--target` (default 0.90).
- The environment, reward, termination and both golden files are unchanged.
- `docs/NEXT_STAGE_PROMPT.md` now says "Prompt" and "task description" instead of naming a tool. No file
  in the repo names the AI or tool (searched, excluding `PHASE*_PROMPT.md`, which is git-excluded).

### Measured numbers

Machine as before (Ryzen 5 5600H, 12 logical CPUs, Windows 11); Python 3.11.18, torch 2.14.1,
stable-baselines3 2.9.2, tensorboard 2.21.0, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6.

| Measurement | Value |
| --- | --- |
| Tests | **101 pass** in about 77 s (94 earlier, 7 training; the training tests take 14 s at most each) |
| Sanity run `sanity_200k`, 8 envs, seed 0, validation every 25,000 steps | 200,704 steps, 287 s wall-clock |
| Validation success (50 levels) at 25k, 50k, 75k, 100k, 125k, 150k, 175k, 200k steps | 0%, 12%, 4%, 2%, 26%, 36%, 34%, 36% |
| Final validation, best model | 36.0% success, 42.0% collisions, 22.0% timeouts, mean return 0.90 |
| Speed while training (iterations 2 to 6) | 2,601 to 3,039 steps/s; 763 steps/s over the run including nine validation passes (about 20 s each, estimated) |
| Evaluation script, 5 episodes of an untrained model (all timeouts) | 3.1 s |
| Checkpoint and resume (short runs with a 512-step interval, scratch folder) | worked; not a committed test |

No held-out number exists yet.

### Known issues

- **Hyperparameters are not on the CLI.** Stage O's levers (learning rate, network size) need either new
  flags or an edit to the `TrainConfig` defaults; either way `config.json` records the values.
- **`VecNormalize` is not implemented** in `train.py` or `evaluate_policy.py`. If Stage O uses it, it must
  save the statistics with the model and load them in the evaluation script, and the validation callback
  needs the same normalisation.
- **Validation is noisy**: 50 episodes give a Wilson interval of about plus or minus 13 points at 36%,
  and the curve dipped from 12% to 2% between 50k and 100k. `best_model.zip` can be a lucky pick.
- **Validation cost**: about 20 s per pass (estimate), so 20 passes in a 2,000,000-step run add roughly
  400 s to about 770 s of training at 2,600 steps/s (a projection, not measured).
- The default checkpoint interval (250,000 steps) has not produced a file in a real run yet (the
  sanity run was shorter). The `DummyVecEnv` fallback is untested.

### Next step (exact)

1. Run `pytest` (expect 101 passed) and `git status --short` (expect clean).
2. Run Stage O step 1 in the background:
   `python scripts/train.py --run-name model_a_v1 --total-timesteps 2000000 --seed 0 --n-envs 8`
   (use the conda interpreter above), poll `runs/model_a_v1/train.log`, then add the row to
   `docs/training_log.md`.
3. Continue with Stage O in `PHASE4_PROMPT.md`.

Resume prompt: *Read PHASE4_PROMPT.md and docs/HANDOFF.md. Run pytest first. Do the next stage described
in HANDOFF.md. Commit after every feature or new function with a plain message and no trailers. Never push.*

## Phase 3 status (updated 2026-11-09)

Both stages are **done and verified, and NOT committed** (the owner asked for no commits and no
git command that changes anything; the index was left as found). First stage ("Stage S"): A, B, C,
LiDAR noise and dropout, their tests, docs. Second stage ("Stage O"): the Gymnasium minimum, D, delay
and backlash, their tests, G, the corner sweep, docs.

### Done

| Item | Where | Commit |
| --- | --- | --- |
| Phase 2 golden file, seeds 0 to 4, recorded before any change | `tests/golden_phase2.json`, `tests/test_golden_phase2.py` | `a42e81c` |
| A. Registry (`ParamSpec`, `range_at(k)`, `default_registry()`) | `src/synthax/randomization/registry.py` | uncommitted |
| B. `DomainParams`, `ParamSampler`, `RandomizationConfig`, env integration, streams | `randomization/sampler.py`, `env/synthax_env.py` | uncommitted |
| C. Mass and friction through `RobotParams`; real wheel radius in the speed conversion | `env/synthax_env.py` | uncommitted |
| E (sensor part). `corrupt_lidar`: Gaussian noise then dropout | `src/synthax/sensors/lidar.py` | uncommitted |
| `gymnasium>=1.0` (was `>=0.29`; no upper limit) | `pyproject.toml`, the only place that states it (CI and the README install from it) | uncommitted |
| D. Validity guard: `check(params, probe=False)`, `run_probe`, `probe_reason`; `ParamSampler.sample_valid` redraw loop with logging; `info["param_rejections"]` | `randomization/guard.py`, `randomization/sampler.py`, `env/synthax_env.py` | uncommitted |
| E (actuator part). `DelayLine`, `Backlash`, applied in `SynthaxEnv.step` | `src/synthax/actuators/wheels.py`, `env/synthax_env.py` | uncommitted |
| `World.robot_tilt()`, used by the probe | `engine/world.py` | uncommitted |
| F tests: 31 first stage, 15 second stage (guard, delay, backlash), 1 report exit code | `tests/test_randomization.py`, `tests/test_solvability.py` | uncommitted |
| G. `--params nominal` or `randomized`, `--obstacles N`; three oracle reports; benchmark on and off | `scripts/solvability_report.py`, `docs/solvability*.md`, `scripts/benchmark.py`, `docs/benchmarks.md` | uncommitted |
| Corner sweep and 1000 probed draws | `scripts/corner_sweep.py` | uncommitted |
| H. README, ROADMAP ticks, `docs/seeds.md`, PROGRESS, benchmarks, this file | docs | uncommitted |

New files: `src/synthax/actuators/`, `src/synthax/randomization/guard.py`, `scripts/corner_sweep.py`,
`docs/solvability_12_obstacles.md`, `docs/solvability_randomized.md`, plus the first-stage files.
`PHASE3_PROMPT.md` and some first-stage files show as staged ("A"); neither stage staged them, and the
index was left alone.

### Not done

- Nothing from the Phase 3 prompt is open except committing (the owner's call). The stop protocol's
  "git status is clean" cannot hold without commits.
- Nothing is BLOCKED; no item failed three times.

### Decisions and values

First stage (unchanged):

- Registry values are exactly the table in the prompt; the one-line rationale per row is a comment
  in `default_registry()`. `ParamSpec` has no `rationale` field.
- `range_at(k)`: `k = 0` gives `(nominal, nominal)`, `k = 1` gives `(low, high)` exactly, other `k`
  scale the distance from nominal (log space for loguniform), clip to the hard limits, and round
  outward for int. Negative `k` raises.
- `ParamSpec` rejects: values not ordered `hard_min <= low <= nominal <= high <= hard_max`, an unknown
  `dist` or `kind`, loguniform with `hard_min <= 0`, an int with a fractional bound, and an int with
  loguniform (not needed, so not supported).
- `ParamSpec.sample` always draws the same number of values from the stream whatever `k` is.
- `ParamSampler` requires the registry names to equal the `DomainParams` fields exactly. A custom
  registry therefore changes ranges, not the set of parameters.
- Delay is in control steps (33.3 ms), not milliseconds as the ROADMAP originally said; ROADMAP says so.
- Streams (also in `docs/seeds.md`): level = `env.np_random` with the Phase 2 calls; parameters =
  `default_rng(SeedSequence(env_seed).spawn(1)[0])`; noise = `default_rng(int(param_rng.integers(0, 2**63 - 1)))`,
  drawn on every reset. The parameter generator is built at `reset(seed=...)`, or at the first reset;
  it uses `self.np_random_seed` (Gymnasium 1.x, now the declared minimum).
- `reset(options={"params": x})`: a `DomainParams` replaces everything; a dict overrides the named
  fields of the sampled (or nominal) set and raises `TypeError` for an unknown name. Forced values are
  **not** checked by the guard (Phase 5 may want values outside the hard limits). Forcing does not
  shift the streams (tested).
- With randomization off, the nominal set is used, with `wheel_radius` taken from `EnvConfig`. With
  randomization on, the radius comes from the registry (absolute 0.045 to 0.055 m).
- Action mapping and observation scaling keep the nominal constants; a 0.06 m radius gives 1.2 m/s
  and the observed speed clips at 1.0 (tested).
- LiDAR noise is applied to the observation only, including the reset observation. The oracle reads
  the true state, so sensor noise does not affect it.
- Golden test: 300 steps with `default_rng(seed)` actions, `reset()` on episode end, SHA-256 over
  observation, reward and the five Phase 2 `info` keys. New `info` keys are not hashed. Do not re-record.

Second stage:

- **Guard, analytic rules** (`check`): every value finite; mass > 0; friction >= 0; radius > 0; delay a
  whole number >= 0; backlash >= 0; noise std >= 0; dropout in [0, 1]. Plus two necessary conditions
  for the probe's speed test: the steady speed after backlash, `(1 - backlash/2) * radius * max_wheel_speed`,
  must be at least 0.5 m/s (this also rejects backlash >= 2), and the traction-limited acceleration
  `min(10 N, mu m g) / m` times `(1 s - delay)` must reach 0.5 m/s (this rejects 200 kg and friction
  0.001). Both use the **default** `EnvConfig` constants.
- **Guard, probe** (`run_probe`, optional): a fresh `SynthaxEnv(EnvConfig(n_obstacles=0))`, level seed 0,
  forced parameters, 30 control steps of action (1, 1) then 30 of (-1, 1), so it goes through the real
  chain (delay, backlash, radius, force actuation). It rejects NaN in pose, velocity or tilt, tilt above
  5 degrees, or a best forward speed (first second) or yaw rate (second second) below 50% of the
  **commanded** value. Commanded means the nominal mapping (1.0 m/s, 6.667 rad/s), i.e. what the agent
  asked for. Tilt is sampled once per control step. About 0.09 s per probe.
- `check` and `run_probe` import `EnvConfig` and `SynthaxEnv` inside the function because the
  environment imports the randomization package (a top-level import would be circular).
- **Redraws**: `ParamSampler.sample_valid(k, max_redraws, probe)` returns `(params, rejections)`. Each
  rejection is a `logging` WARNING on `synthax.randomization.sampler` with the reason and the parameter
  dict. It raises `RuntimeError` when the first draw and all `max_redraws` redraws are rejected.
  `sample(k)` is unchanged and unguarded. Rejected draws consume the parameter stream (documented in
  `docs/seeds.md`); runs stay deterministic.
- `RandomizationConfig` gained `probe: bool = False`. Off by default because it adds about 0.09 s per
  reset; the env runs only the analytic rules unless it is set.
- **Delay**: `DelayLine(n)` is a deque of `n` zero float32 actions, rebuilt at every reset; `n = 0`
  returns the input unchanged. **Backlash**: `Backlash(w)` keeps `out` (zeros at reset) and returns
  `clip(out_prev, in - w/2, in + w/2)`; `w = 0` returns exactly the input values. Order in `step`: clip
  to [-1, 1], delay, backlash, times `max_wheel_speed`, real radius, `drive_force`. The observation's
  previous action is the clipped action the agent issued (tested).
- `solvability_report.py --params randomized` uses `RandomizationConfig()` (k = 1, analytic guard) with
  environment seed = level seed per episode. The exit-1 threshold applies to every setting.
- Corner sweep: corners are every combination of `(low, high)` (training) or `(hard_min, hard_max)`
  (hard limits) over the 7 entries; each gets the analytic rules and the probe. The script exits 1 on any
  NaN or rejected corner. **No hard limit needed narrowing.**

### Measured numbers

Machine as in "Measured numbers" below (Ryzen 5 5600H laptop, Python 3.11.18, pybullet 3.2.5,
gymnasium 1.3.0, numpy 2.4.6).

| Measurement | Value |
| --- | --- |
| Tests | **93 pass** in about 34 s (12 engine, 12 solvability, 12 env, 6 actuation, 5 golden, 46 randomization) |
| Phase 2 golden match, randomization off, with delay and backlash in place | 5 of 5 seeds |
| `check_env` with randomization on (via `gym.make`, warnings as errors) | passes |
| Rejections, default registry, 1000 draws at k = 1, analytic rules (test) | 0 |
| Rejections, default registry, 1000 draws at k = 1 (seed 0), with probe (`corner_sweep.py`) | 0; max tilt 0.24 degrees; weakest 0.867 of commanded speed, 0.864 of yaw rate |
| Corner sweep, 128 corners at the training range, probed | 0 NaN, 0 rejected, max tilt 0.24 degrees, weakest 0.853 speed, 0.854 yaw |
| Corner sweep, 128 corners at the hard limits, probed | 0 NaN, 0 rejected, max tilt 0.26 degrees, weakest 0.586 speed, 0.678 yaw (threshold 0.5) |
| Bad registry (mass to 200 kg, friction to 0.001), 20 guarded draws | rejections > 0, one log record per rejection, accepted sets finite over 60 steps (test) |
| **Oracle (a)** nominal, 6 obstacles, seeds 10000 to 10999 | **1000 / 1000 = 100.0%**, median 291 steps, mean return 15.05 (identical to Phase 2) |
| **Oracle (b)** nominal, 12 obstacles (all 12 placed in every level) | **1000 / 1000 = 100.0%**, median 390 steps, mean return 14.08 |
| **Oracle (c)** randomized at k = 1, 6 obstacles | **1000 / 1000 = 100.0%**, median 296 steps, mean return 15.00; no failures, so no failure mode |
| Report with a zero-action oracle (test, 2 seeds) | exits 1, "FAIL", 2 timeouts |
| `SynthaxEnv` random actions, 3000 steps, randomization off and on | 2,452 and 2,348 env steps/s (19,620 and 18,781 physics steps/s), about 4% cost |

The three oracle runs and the corner sweep ran at the same time, so the reports' wall-clock times
(224, 304, 237 s) are inflated; the success numbers are unaffected. The benchmark's physics-only row was
27,049 steps/s against 36,901 in Phase 2 with unchanged code, so the machine was slower in that run;
only the on/off comparison within the run is meaningful.

### Known issues

- **The 99% gate still does not discriminate**: 100% at 12 obstacles and 100% under randomization at
  k = 1. It would need denser levels, a smaller arena or k > 1 to measure anything. Its exit-1 branch is
  now covered by a test with a zero-action oracle.
- **The guard uses the default `EnvConfig`**: an env with a different `max_wheel_speed`, `control_hz` or
  `track_width` is checked against the default constants.
- **Forced parameters are not guarded**, by design (see Decisions).
- **Probe tilt is sampled per control step** (every 8 physics steps), so a spike inside one control step
  would be missed.
- **Hard-limit margin**: the weakest hard-limit corner reaches 0.586 of the commanded speed against the
  0.5 threshold. Widening the hard limits of mass, friction, radius, backlash or delay will likely start
  producing rejections.
- **Phase 2 golden hashes are platform-bound**: `tests/golden_phase2.json` was recorded on Windows
  AMD64, Python 3.11, numpy 2.4.6, pybullet 3.2.5, and does not reproduce on Linux (float rounding
  differs and wall contacts amplify it), which failed CI. The file now carries a `fingerprint`;
  `test_matches_phase2_golden` runs strictly when it matches this machine and skips otherwise. The
  hashes were not re-recorded. A platform-independent test covers off-vs-off and `scale_k=0.0`-vs-off.
- `docs/NEXT_STAGE_PROMPT.md` (the Phase 2 prompt) names the tool it was written for; the Phase 3
  definition of done says no AI or tool names in the repo. Not touched in either stage.
- `PHASE3_PROMPT.md` sits in the repo root; its first lines say not to copy it into the repo.

### Owner questions before Phase 4

1. Make the 99% gate harder (more obstacles, smaller arena, or k > 1), or accept that it does not
   discriminate?
2. Should the env run the physics probe on every draw by default (about 0.09 s per reset)?
3. Should Phase 5 evaluation worlds at k > 1 or forced parameters go through the guard?

### Next step (exact)

1. Run `pytest` (expect 93 passed).
2. Review the uncommitted diff and commit it (suggested split: registry and sampler; guard; env
   integration, actuators and sensors; scripts and reports; docs). `git status` should then be clean.
3. Answer the owner questions above, then start Phase 4 (baseline training, Model A).

Resume prompt: *Read docs/HANDOFF.md and ROADMAP.md. Run pytest first. Phase 3 is done; start Phase 4.*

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
  `World.load(level, robot=RobotParams())`; `World.reset()` keeps the params. The env builds
  `RobotParams` from the episode's `DomainParams` (Phase 3).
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
$PY scripts/solvability_report.py --seeds 1000 --start-seed 10000 --obstacles 12 --out docs/solvability_12_obstacles.md
$PY scripts/solvability_report.py --seeds 1000 --start-seed 10000 --params randomized --out docs/solvability_randomized.md
$PY scripts/corner_sweep.py --draws 1000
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

See "Next step (exact)" in the Phase 3 status section at the top. Owner decisions from Phase 2
(differential-drive robot, D/R/E definitions, frictionless-ground tyre model) were settled in the
Phase 3 prompt, except that D/R/E stays a draft. B1 (CI on GitHub) is still unverified.
