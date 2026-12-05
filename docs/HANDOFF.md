# Handoff: Phase 5 Stage S done, updated 2026-11-21

Phase 2 was done in two parts (A2, A3, A6, A7, B1 to B3 first; A1, A4, A5 after).
**Phase 2 is complete.** Nothing is pushed; there is no PR. Phase 3 is done but not committed:
see the next section. The rest of this file describes Phase 2 and is still accurate except where the
Phase 3 section says otherwise.

## Later phases (updated 2026-11-26)

Phase 6 (scene platform) and Phase 7 (junction) are described in `docs/PHASE6_STATUS.md` and
`docs/PHASE7_STATUS.md`. Phase 7 Stage 7C is not done.

Phase 5 Stage T is done (2026-12-05): all nine runs finished healthy; see "Stage T done" below. Stage E is
done too: verdict and numbers in `docs/report.md` (tag `phase5-results`); criterion 3 is not met.

## Phase 5 status (updated 2026-12-05)

### Stage T done (2026-12-05)

All nine runs (`model_a_s1` to `model_a_s4`, `model_b_s0` to `model_b_s4`) finished with exit status 0
at 5,001,216 steps. Each has `model.zip`, `best_model.zip`, both VecNormalize files and 21 validation
rows. Nothing was tuned, and no held-out evaluation was looked at during training. `model_b_s2` was retrained from
scratch after the laptop slept during the first attempt. The partial folder was deleted. Entries,
best checkpoints and wall-clock times are in `docs/training_log.md`. The next stage is **Stage E**.


**Stage S is done. Stage T (training) and Stage E (evaluation and report) are not done.** The next
session is **Stage T**. Nothing is pushed. Nothing is BLOCKED. The prompt is `PHASE5_PROMPT.md`
(git-excluded via `.git/info/exclude`, never committed).

### Done (Stage S)

| Item | Where | Commit |
| --- | --- | --- |
| Approved definitions, primary metric, worlds, honesty note | `docs/evaluation.md` | `ed3040d` |
| Evaluation levels 30000 to 30999 | `docs/seeds.md` | `4089cdf` |
| A. `HiddenEffects` (opt-in), `World.push`, `EnvConfig.hidden_effects` | `src/synthax/actuators/hidden.py`, `engine/world.py`, `env/synthax_env.py` | `621295f` |
| A tests (6) | `tests/test_hidden_effects.py` | `2f4d224` |
| B. `synthax.eval` (worlds, stats, report) | `src/synthax/eval/` | `8164a3a` |
| B tests (10 plus 1 scipy cross-check that skips) | `tests/test_eval.py` | `13e7cbf` |
| C. `evaluate_worlds.py` with test | `scripts/`, `tests/test_evaluate_worlds.py` | `6274b0d`, `9db9250` |
| C. `run_phase5_training.py` with test | `scripts/`, `tests/test_run_phase5_training.py` | `62f4571`, `32ddd58` |
| C. `phase5_report.py` with test | `scripts/`, `tests/test_phase5_report.py` | `907556c`, `fbb9951` |
| `solvability_report.py --params hrp` | `scripts/solvability_report.py` | `9eccba7` |
| HRP strengths fixed, oracle check recorded (before any policy evaluation) | `docs/evaluation.md` | `9e3cb87` |
| D. README Phase 5, training log, ROADMAP ticks, PROGRESS | docs | `a94b8e7`, `cf52f41`, `80d9537`, `f60b334` |

### Not done

- Stage T: the nine trainings (`model_a_s1` to `model_a_s4`, `model_b_s0` to `model_b_s4`).
- Stage E: `evaluate_worlds.py` on all 10 models, `phase5_report.py`, the conclusion in
  `docs/report.md`, criterion 3 met or not met.
- ROADMAP Phase 5: "Train Model B", "multiple seeds and significance", "report card" not ticked.

### Decisions and values

- **Validation for Model B**: `train.py` already validates in the training world. `Validation`
  builds its env from the run's `EnvConfig` (randomization included) and `run_episodes` resets with
  environment seed = level seed, so parameter draws are deterministic per level. No change, so no
  fix commit (`smoke_b`'s `config.json` and run confirm it).
- **Hidden effects**: `HiddenEffects(wind_fraction=0.25, gust_amplitude=0.5, gust_period=5.0,
  vibration_std=0.15)`, not in the registry. Wind: direction and gust phase drawn per episode,
  force `wind_fraction * 10 N * (1 + gust_amplitude * sin(2 pi t / gust_period + phase))`, applied
  every physics step through `World.push` at the body centre, world frame. Vibration: Gaussian noise
  added to both normalized wheel commands after backlash, every control step, **not clipped**
  (the speed controller's force cap still limits the effect). Its generator is the second child of
  `SeedSequence(env_seed).spawn(2)`. The first child is the existing parameter stream, unchanged.
  Nothing is drawn from it when the effects are off; a zero-strength setting is bit-identical to off
  (tested).
- **Final HRP strengths = the starting values**, fixed and committed (`9e3cb87`) before any policy
  ran in HRP. Oracle on development levels 0 to 999: 1000 / 1000 both nominal and HRP, median steps
  286 to 325.5, mean return 15.05 to 14.76, collisions 0 in both. No other strength was tried.
- **Worlds** (`synthax.eval.world_config`): D = `EnvConfig()`; R = randomization at k = 1; E = k = 3
  (the env's analytic guard stays on, but it cannot reject a set inside the hard limits, so E is in
  effect unguarded); HRP = `EnvConfig(hidden_effects=HRP_EFFECTS)`. Curve points k = 0, 1, 3 reuse
  D, R, E on levels 30000 to 30499; k = 0.5, 1.5, 2.0, 2.5 run separately. 6,000 episodes per model.
- **Pairing**: environment seed = level seed in every world (the same rule as validation), so both
  models face identical episodes. R, E and the curve share the underlying uniform draws per level
  (common random numbers).
- **Statistics**: exact one-sided permutation test of Mann-Whitney U over all C(10, 5) = 252 splits,
  ties counted one half. For lower-is-better metrics (RGS) the values are negated for the test. The
  bootstrap uses 10,000 resamples, percentile interval, numpy seed 0, each group resampled
  separately. The report shows differences and Cliff's delta as raw B minus A. Group means carry a
  bootstrap interval of the mean. RGS tests are "n/a" if any model's D success is 0.
- **Restart logic** of `run_phase5_training.py`: skip if `model.zip` exists; `--resume` if a
  checkpoint exists (resume with the linear schedule is still untried); a folder with neither stops
  the script with a message. A failed run is reported and the script moves on to the next. It exits 1
  if any run failed.
- `phase5_report.py` keeps any text in `docs/report.md` from `## Conclusion` onward when it is
  rerun, so the Stage E conclusion survives a regeneration.
- `wilson` is duplicated in `synthax.eval.stats`. The copy in `scripts/evaluate_policy.py` imports
  SB3, so the torch-free library cannot import it. The script was not refactored.

### Measured numbers

Same machine and software as Phase 4B (Ryzen 5 5600H, 12 logical CPUs, Windows 11; Python 3.11.18,
torch 2.14.1, stable-baselines3 2.9.2, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6; scipy not installed).

| Measurement | Value |
| --- | --- |
| Tests | **125 passed, 1 skipped** (scipy cross-check) in about 145 s; golden and layout-hash tests unchanged and passing |
| `test_evaluate_worlds.py` (torch) | about 25 s |
| Oracle HRP, levels 0 to 999 | 1000 / 1000, median 325.5 steps (nominal 286), 296 s |
| `smoke_b`, 200,000 steps, randomization on | 200,704 steps, validation 45% (collision 50%) on 100 levels in its own world, about 173 s (shared CPU) |
| `evaluate_worlds.py` on `model_a_v4` (dry run) | 6,000 episodes in **419.6 s** with 6 workers; D 79.5%, R 76.2%, E 68.4%, **HRP 78.7%**; k = 0.5 / 1.5 / 2.0 / 2.5: 80.2 / 74.6 / 71.6 / 72.6% |
| Estimated Stage E evaluation time | 10 x 420 s, about 70 min (under 90, so the curve keeps 500 levels) |

### Known issues

- **HRP is mild for the trained policy.** In the dry run `model_a_v4` lost only 0.8 points from D to
  HRP (79.5% to 78.7%), less than from D to R (3.3 points). With strengths this weak, the primary
  metric may not separate the models, and a null result becomes likely. By the pre-registration rule
  the strengths were **not** changed after this was seen. The dry run was not supposed to inform any
  definition, so any change is the owner's call (see questions) and must be recorded here and in the
  report.
- A first dry run was started before the strengths commit and stopped at once. It wrote nothing and
  no number was seen. It was rerun after `9e3cb87`.
- Docs-only commits were made without rerunning the full suite in between. The last full run, just
  before `9eccba7` and `9e3cb87`, was green, and no code changed after it.
- `smoke_b` is kept in `runs/smoke_b/` (git-ignored); the name marks it as not a result.
- The `DummyVecEnv` fallback and resume with a linear schedule are still untested.

### Owner question before Stage T

1. HRP looks weak for a trained policy (dry run: D 79.5% against HRP 78.7% for `model_a_v4`). Keep the
   pre-registered strengths as they are (the default, which honours the pre-registration), or allow a
   change? Any change would have to be oracle-only, recorded as a deviation that came after seeing a
   dry-run number, and stated in the report.

### Next step (exact)

1. Run `pytest` (expect 125 passed, 1 skipped) and `git status --short` (clean apart from prompt files).
2. Stage T: run in the background, without blocking:
   `python scripts/run_phase5_training.py > runs/phase5_training.log 2>&1` (about 50 min per run,
   about 8 h). Do not tune anything and do not run `evaluate_worlds.py` during Stage T. As each run
   finishes, add its row and entry to `docs/training_log.md` (own commit): steps, wall-clock, best
   checkpoint and its validation success in its own training world. A crash: record it, rerun once,
   mark BLOCKED on a second failure.
3. Then Stage E, as in `PHASE5_PROMPT.md`.

Resume prompt: *Read PHASE5_PROMPT.md and docs/HANDOFF.md. Run pytest first. Do the next stage described
in HANDOFF.md. Commit after every feature or new function with a plain message and no trailers. Never push.*

## Phase 4B status (updated 2026-11-20)

**Phase 4 is closed.** `PHASE4B_PROMPT.md` steps 1 to 6 are done. Two more configurations were run;
neither reached 90% on validation, so by the owner's decision Model A is accepted at its held-out figure:
**808 / 1000 = 80.8% (Wilson 95%: 78.2% to 83.1%)**, below the 90% goal, stated in `docs/model_a.md`.
Held-out seeds 10000 to 10999 were used exactly once. Nothing is pushed. Nothing is BLOCKED.

### Done

| Item | Where | Commit |
| --- | --- | --- |
| `--lr-schedule constant\|linear` with test | `scripts/train.py`, `tests/test_training.py` | `44cd59a` |
| `--learning-rate` with test | same | `855da64` |
| `--net-arch` with test (also checks `evaluate_policy.py` loads it with no extra flag) | same | `a777df7` |
| `--ent-coef` with test | same | `d549b2c` |
| README options | `README.md` | `1fc23fc` |
| Run `model_a_v4` logged | `docs/training_log.md` | `91513d0` |
| Run `model_a_v5` logged | `docs/training_log.md` | `4956f15` |
| Final Model A choice, written before the held-out run | `docs/training_log.md` | `dcef4bb` |
| Held-out evaluation | `docs/model_a.md`, `docs/model_a.json` | `5cd67dd` |
| Held-out figure in the log, ROADMAP tick, PROGRESS | `docs/training_log.md`, `ROADMAP.md`, `docs/PROGRESS.md` | `f42838a`, `cdce417`, `dca72af` |

`--eval-episodes` and `--eval-freq` already existed; their defaults (50, 100,000) are unchanged. All new
options default to the old values, so earlier runs reproduce. Run folders (git-ignored):
`runs/model_a_v4/`, `runs/model_a_v5/` as before (`config.json`, `train.log`, `validation.csv`, `tb/`,
`checkpoints/`, `best_model.zip`, `best_vecnormalize.pkl`, `model.zip`, `vecnormalize.pkl`).

### Not done

- The 90% goal: not met (owner accepted Model A at 80.8%).
- ROADMAP Phase 4 exit line: left as written, with a note that the target was not reached.

### Decisions and values

- Final Model A: **`runs/model_a_v4/best_model.zip` (4,250,000 steps) with `best_vecnormalize.pkl`**.
  Config: PPO `[64, 64]`, 8 environments, `n_steps` 512, batch 256, 10 epochs, learning rate 3e-4 decaying
  linearly to 0, gamma 0.99, GAE lambda 0.95, clip 0.2, entropy 0.0, reward-only VecNormalize, seed 0,
  randomization off; code at `d549b2c`.
- Choice: best checkpoint on all 100 validation levels. `model_a_v3` and `model_a_v4` tie at 84 / 100; the
  tie rule's first criterion (earlier checkpoint: 4,250,000 against 4,600,000) picks `model_a_v4`, though
  `model_a_v3` is the simpler configuration. `model_a_v4` is also the one picked on all 100 levels.
- v5 lever: larger network, not the entropy coefficient, because v4's validation was stable (13 passes from
  2,000,000: mean 78.8%, standard deviation 3.2 points), the KL stayed at or below 0.008, the action std ended
  at 0.32 (not overconfident) and 14 of its 16 failed levels were the same for the best and the final model.
- **Model B budget: 5,000,000 steps** (5,001,216 actual).
- Diagnosis evaluations of v4 and v5 on validation levels were written to the scratch folder, not the repo;
  the numbers are in `docs/training_log.md`.

### Measured numbers

Same machine and software as Stage O (Ryzen 5 5600H, 12 logical CPUs, Windows 11; Python 3.11.18, torch
2.14.1, stable-baselines3 2.9.2, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6, tensorboard 2.21.0).

| Run | Best checkpoint | 100 validation levels, best | Collisions / timeouts | Final model | Wall-clock |
| --- | --- | --- | --- | --- | --- |
| `model_a_v2` | 1,700,000 | 78 / 100 | 17 / 5 | 72 / 100 | 2,709 s |
| `model_a_v3` | 4,600,000 | 84 / 100 | 13 / 3 | 78 / 100 | 2,716 s |
| `model_a_v4` | 4,250,000 | **84 / 100** (75.6% to 89.9%) | 12 / 4 | 80 / 100 | 3,049 s |
| `model_a_v5` | 3,750,000 | 82 / 100 (73.3% to 88.3%) | 12 / 6 | 80 / 100 | 3,048 s |

(`model_a_v1`'s best is the same model as `model_a_v2`'s.) Held-out, `model_a_v4` best: 808 / 1000 = 80.8%
(78.2% to 83.1%), 154 collisions, 38 timeouts, median 269.5 steps to goal (oracle 291), 222.6 s for 1,000
episodes; `evaluate_policy.py` exit status 1 (below 0.90), as expected. Training about 1,640 steps/s overall
including 21 validation passes of 100 episodes. All Phase 4 training: 13,022 s. Tests: **103 pass** in
about 125 s.

### Known issues

- **Collisions are the main failure** (154 of 192 held-out failures); successful episodes are faster than the
  oracle. The environment's reward and termination were not changed (the ground rules forbid it without the
  owner).
- **Selection bias**: validation 84% against held-out 80.8%; the held-out figure is the one to quote.
- **Held-out seeds 10000 to 10999 are now spent for Model A.** Phase 5 comparisons need a decision on which
  seeds to use (see questions).
- The `DummyVecEnv` fallback is still untested; `--resume` with `--lr-schedule linear` was not tried.

### Owner questions before Phase 5

1. Should Model B use exactly `model_a_v4`'s configuration (linear decay, reward-only VecNormalize,
   `[64, 64]`) and the same selection rule (best of 100 validation levels every 250,000 steps)?
2. Which level seeds should Phase 5 evaluate both models on, now that 10000 to 10999 were used for Model A's
   one-time evaluation? Re-using them for the A-versus-B comparison would be a different use (comparison,
   not tuning), but it is your call.

### Next step (exact)

1. Run `pytest` (expect 103 passed) and `git status --short` (expect clean apart from untracked prompts).
2. Get the owner's answers above, then start Phase 5 with Model B at 5,000,000 steps, for example
   `python scripts/train.py --run-name model_b_v1 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize --lr-schedule linear --eval-episodes 100 --eval-freq 250000 --randomization on`.

Resume prompt: *Read PHASE4B_PROMPT.md and docs/HANDOFF.md. Run pytest first. Continue from the status in
HANDOFF.md. Commit after every feature or new function with a plain message and no trailers. Never push.*

## Phase 4 Stage O status (2026-11-18; superseded by the Phase 4B status above)

**Stage S (pipeline) and Stage O (training) are done. Model A did NOT reach the 90% target** within the
3-configuration tuning budget, so the held-out evaluation was **not** run and `docs/model_a.md` does not
exist. Per the prompt's step 4 this stage stops here and asks the owner (see "Owner questions").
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
| Sanity run `sanity_200k` (Stage S) | `docs/training_log.md` | `8592a93` |
| Stage O run 1, `model_a_v1` (baseline, 2M steps) | `docs/training_log.md` | `3e64844` |
| Stage O run 2, `model_a_v2` (5M steps) | `docs/training_log.md` | `307d32b` |
| `--vec-normalize` in `train.py`, `--vecnormalize` in `evaluate_policy.py` | `scripts/train.py`, `scripts/evaluate_policy.py` | `b6f19c1` |
| Test for the VecNormalize options (training tests now 8) | `tests/test_training.py` | `1e7c8f6` |
| Stage O run 3, `model_a_v3` (5M steps plus VecNormalize) | `docs/training_log.md` | `d99744c` |
| README options, ROADMAP notes (third item not ticked), PROGRESS | `README.md`, `ROADMAP.md`, `docs/PROGRESS.md` | `88d3639`, `715e9b2`, `5ff52cf` |

Run folders (git-ignored): `runs/sanity_200k/`, `runs/model_a_v1/`, `runs/model_a_v2/`, `runs/model_a_v3/`,
each with `config.json`, `train.log`, `validation.csv`, `tb/`, `checkpoints/`, `best_model.zip`, `model.zip`
(`model_a_v3` also has `vecnormalize.pkl`, `best_vecnormalize.pkl` and one statistics file per checkpoint).
Nothing is BLOCKED.

### Not done

1. Model A at 90% on validation: not reached. Best: `runs/model_a_v3/best_model.zip` (4,600,000 steps)
   with `best_vecnormalize.pkl`.
2. The held-out evaluation on seeds 10000 to 10999 and `docs/model_a.md` with its JSON: not run, because
   the prompt runs it only for a configuration that meets the target on validation.
3. ROADMAP Phase 4 third item and the Phase 4 exit: not ticked.

### Decisions and values (Stage O)

- **Tuning budget** "at most 3 configurations" is read as including the baseline: `model_a_v1` (baseline),
  `model_a_v2` (lever 1, more steps), `model_a_v3` (lever 2, VecNormalize). If the owner meant 3 beyond the
  baseline, one more configuration is allowed.
- **One lever at a time, cumulative**: `model_a_v3` keeps `model_a_v2`'s 5,000,000 steps and adds
  VecNormalize; all three runs use seed 0 and the starting hyperparameters otherwise.
- **`model_a_v2` was a fresh run, not a resume** of `model_a_v1`. Its validation passes up to 2,000,000 match
  `model_a_v1` exactly (constant learning rate, same seed), so runs are reproducible from the seed on this
  machine.
- **VecNormalize normalises rewards only** (`norm_obs=False, norm_reward=True, gamma=0.99`), because the
  prompt names "reward normalisation" and the observations are already scaled to [-1, 1]. The statistics are
  still saved (`vecnormalize.pkl` final, `best_vecnormalize.pkl` with each new best,
  `checkpoints/model_vecnormalize_<steps>_steps.pkl` via `CheckpointCallback(save_vecnormalize=True)`),
  reloaded on `--resume`, and applied by validation and by `evaluate_policy.py --vecnormalize` through
  `normalize_obs` (a no-op while `norm_obs` is off). `run_episodes(model, env, seeds, norm=None)` takes the
  wrapper; returns are always raw rewards. Flag recorded as `train.vec_normalize` in `config.json`.
- **Diagnosis numbers on all 100 validation levels** (20000 to 20099) were produced with `evaluate_policy.py`
  into the scratch folder, not the repo; they are in `docs/training_log.md`. Held-out levels were never used.

### Measured numbers

Machine and software as in Stage S (Ryzen 5 5600H, 12 logical CPUs, Windows 11; Python 3.11.18, torch 2.14.1,
stable-baselines3 2.9.2, tensorboard 2.21.0, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6).

| Run | Steps | Wall-clock | Best validation (50 levels) | 100 validation levels, best model | Collisions / timeouts (100 levels) |
| --- | --- | --- | --- | --- | --- |
| `model_a_v1` | 2,002,944 | 1,213 s (about 1,650 steps/s overall) | 78% at 1,700,000 | same model as `model_a_v2` best | see `model_a_v2` |
| `model_a_v2` | 5,001,216 | 2,709 s (about 1,850 steps/s) | 78% at 1,700,000 | 78 / 100 (68.9% to 85.0%) | 17 / 5 |
| `model_a_v3` | 5,001,216 | 2,716 s (about 1,840 steps/s) | **88% at 4,600,000** | **84 / 100 (75.6% to 89.9%)** | 13 / 3 |

- Final models (`model.zip`) on 100 validation levels: `model_a_v2` 72 / 100 (19 collisions, 9 timeouts),
  `model_a_v3` 78 / 100 (19 collisions, 3 timeouts).
- Mean over the 42 validation passes from 1,000,000 steps: `model_a_v3` 80.1% success, 12.1% collisions;
  `model_a_v2` 68.9%, 20.3%.
- Speed while training: about 3,400 steps/s in the first iterations; validation passes (50 episodes) bring
  the overall rate to about 1,650 to 1,850 steps/s.
- Tests: **102 pass** in about 99 s (94 earlier, 8 training).
- Total training time for Stage O: 6,638 s (about 1 h 51 min) over the three runs.

### Known issues

- **Target not met.** Failures are mostly collisions. In `model_a_v3` the action standard deviation falls to
  0.15 while the per-update KL rises to 0.020, and validation falls from 88% at 4,600,000 steps to 76% at
  the end, so late training is unstable. Successful episodes are faster than the oracle (median 264 to 268
  steps against 291): the policy drives fast and clips obstacles on some levels.
- **Validation is noisy**: 50 episodes give about plus or minus 10 to 13 points; passes swing by up to 12
  points. `best_model.zip` is picked on 50 levels, so its 88% overstates it (84 / 100 on all 100 levels).
- **Hyperparameters other than VecNormalize are not on the CLI.** A larger network or a lower learning rate
  needs new flags or an edit to the `TrainConfig` defaults; `config.json` records the values either way.
- The `DummyVecEnv` fallback is still untested.

### Owner questions

1. Allow more tuning? The budget is used up under my reading (baseline counted). The next lever in the
   prompt's order is a larger network (`[128, 128]`); the evidence (rising KL, late instability) points more
   to a lower learning rate or a linear decay to zero. Which, and how many more configurations?
2. Or accept the current best (`model_a_v3` best model, 84 / 100 on validation) as Model A, run the held-out
   evaluation once, and record that it is below target? That would change the Phase 4 success criterion,
   which the prompt says needs your decision.
3. Should validation use all 100 validation levels (20000 to 20099) instead of 50, to make the best-model
   pick less noisy? It costs about 25 s per pass instead of about 12 s.

### Next step (exact)

1. Run `pytest` (expect 102 passed) and `git status --short` (expect clean).
2. Wait for the owner's answers above. Do not run the held-out evaluation until a configuration reaches 90%
   on validation or the owner says otherwise.
3. If more tuning is allowed: add the flag for the chosen lever to `train.py` (and `config.json`), commit it
   with a test, then for example
   `python scripts/train.py --run-name model_a_v4 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize`
   plus the new flag, log the row in `docs/training_log.md`, and continue with Stage O step 3 if it passes.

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
