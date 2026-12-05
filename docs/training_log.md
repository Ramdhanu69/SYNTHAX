# Training log

One row per training run, failures included. Run folders (`runs/<name>/`, git-ignored) hold the
full `config.json`, `train.log`, `validation.csv` and TensorBoard files. Validation success is on
levels 20000 to 20049 (`docs/seeds.md`; 20000 to 20099 for `model_a_v4`, `model_a_v5` and the Phase 5 runs), deterministic policy. Held-out success (levels 10000 to
10999) is run once, for the final configuration only.

Machine for all rows: AMD64 Family 25 Model 80 (Ryzen 5 5600H), 12 logical CPUs, Windows 11,
Python 3.11.18, torch 2.14.1, stable-baselines3 2.9.2, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6.
Starting configuration: PPO `MlpPolicy` `[64, 64]`, 8 environments, `n_steps` 512, batch 256,
10 epochs, learning rate 3e-4, gamma 0.99, GAE lambda 0.95, clip 0.2, entropy 0.0, seed 0,
randomization off.

| Run | Config differences | Steps | Validation success (best) | Held-out success | Notes |
| --- | --- | --- | --- | --- | --- |
| `sanity_200k` | Starting configuration; validation every 25,000 steps instead of 100,000 | 200,704 | 36.0% (collision 42.0%, timeout 22.0%) | not run | Stage S pipeline check, not a Model A attempt. 287 s wall-clock including nine validation passes. |
| `model_a_v1` | Starting configuration (baseline) | 2,002,944 | 78.0% at 1,700,000 (collision 20.0%, timeout 2.0%); final 64.0% | not run | Below the 90% target. Still improving at the end; 1,213 s wall-clock. |
| `model_a_v2` | 5,000,000 steps (tuning configuration 2 of 3: more steps) | 5,001,216 | 78.0% at 1,700,000 (same model as `model_a_v1`); best after 2,000,000 is 76.0%; final 74.0% | not run | Below the 90% target. Plateau near 70% from 2,600,000; 2,709 s wall-clock. |
| `model_a_v3` | 5,000,000 steps plus `--vec-normalize` (reward normalisation; tuning configuration 3 of 3) | 5,001,216 | 88.0% at 4,600,000 (collision 10.0%, timeout 2.0%); final 76.0% | not run | Below the 90% target; best of the three. 84 / 100 on all validation levels. 2,716 s wall-clock. |
| `model_a_v4` | `model_a_v3` plus `--lr-schedule linear` (3e-4 to 0); validation on all 100 levels every 250,000 steps (Phase 4B configuration 1 of 2) | 5,001,216 | 84.0% at 4,250,000 on 100 levels (collision 12.0%, timeout 4.0%); final 80.0% | **80.8%** (808 / 1000, Wilson 95%: 78.2% to 83.1%; 154 collisions, 38 timeouts) | Final Model A (`best_model.zip`, 4,250,000 steps). Below the 90% target. 3,049 s wall-clock. `docs/model_a.md`. |
| `model_a_v5` | `model_a_v4` plus `--net-arch 128,128` (Phase 4B configuration 2 of 2) | 5,001,216 | 82.0% at 3,750,000 on 100 levels (collision 12.0%, timeout 6.0%); final 80.0% | not run | Below the 90% target and below `model_a_v4`. Slower and noisier learning; 3,048 s wall-clock. |
| `smoke_b` | `model_a_v4` configuration with `--randomization on`, 200,000 steps (Phase 5 Stage S smoke run) | 200,704 | 45.0% on 100 levels in its own training world (randomized, k = 1; collision 50.0%) | not run | Pipeline check for Model B, not a result. One validation pass at the end. About 173 s wall-clock, slowed by two oracle runs at the same time. |
| `model_a_s1` | `model_a_v4` configuration, seed 1 (Model A, Phase 5) | 5,001,216 | 74.0% at 3,500,000 on 100 levels, nominal (collision 16.0%, timeout 10.0%); final 68.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,165 s wall-clock. |
| `model_a_s2` | `model_a_v4` configuration, seed 2 (Model A, Phase 5) | 5,001,216 | 86.0% at 4,750,000 on 100 levels, nominal (collision 11.0%, timeout 3.0%); final 84.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,055 s wall-clock. |
| `model_a_s3` | `model_a_v4` configuration, seed 3 (Model A, Phase 5) | 5,001,216 | 85.0% at 4,750,000 on 100 levels, nominal (collision 9.0%, timeout 6.0%); final 85.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,117 s wall-clock. |
| `model_a_s4` | `model_a_v4` configuration, seed 4 (Model A, Phase 5) | 5,001,216 | 74.0% at 4,500,000 on 100 levels, nominal (collision 4.0%, timeout 22.0%); final 74.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,743 s wall-clock. |
| `model_b_s0` | `model_a_v4` configuration, seed 0, `--randomization on` (Model B, Phase 5) | 5,001,216 | 71.0% at 5,000,000 on 100 levels, randomized, k = 1 (collision 16.0%, timeout 13.0%); final 71.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,944 s wall-clock. |
| `model_b_s1` | `model_a_v4` configuration, seed 1, `--randomization on` (Model B, Phase 5) | 5,001,216 | 70.0% at 3,500,000 on 100 levels, randomized, k = 1 (collision 17.0%, timeout 13.0%); final 65.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 3,463 s wall-clock. |
| `model_b_s2` | `model_a_v4` configuration, seed 2, `--randomization on` (Model B, Phase 5) | 5,001,216 | 84.0% at 5,000,000 on 100 levels, randomized, k = 1 (collision 12.0%, timeout 4.0%); final 84.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 2,583 s wall-clock. Retrained from scratch: the first attempt was interrupted when the laptop slept and its partial folder was deleted. |
| `model_b_s3` | `model_a_v4` configuration, seed 3, `--randomization on` (Model B, Phase 5) | 5,001,216 | 60.0% at 5,000,000 on 100 levels, randomized, k = 1 (collision 24.0%, timeout 16.0%); final 60.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 2,725 s wall-clock. |
| `model_b_s4` | `model_a_v4` configuration, seed 4, `--randomization on` (Model B, Phase 5) | 5,001,216 | 66.0% at 3,750,000 on 100 levels, randomized, k = 1 (collision 10.0%, timeout 24.0%); final 64.0% | n/a (Phase 5 evaluation: `docs/report.md`) | 2,627 s wall-clock. |

## sanity_200k

Validation success by step: 25,000: 0%; 50,000: 12%; 75,000: 4%; 100,000: 2%; 125,000: 26%;
150,000: 36%; 175,000: 34%; 200,000: 36%; 200,704 (final): 36%. Success is above zero and rising
over the run, with a dip between 50,000 and 100,000.

Speed: 2,601 to 3,039 environment steps per second in iterations 2 to 6 (4,096 steps each, before
the first validation pass); 763 steps per second over the whole run, because each of the nine
50-episode validation passes takes about 20 s (an estimate: the time left over after 200,704 steps
at about 2,600 steps per second). The 200,000 requested steps round up to 49 iterations of 4,096.

## model_a_v1

Command: `python scripts/train.py --run-name model_a_v1 --total-timesteps 2000000 --seed 0 --n-envs 8`.
Wall-clock 1,213 s (start 16:08:56, `model.zip` saved 16:29:08), about 1,650 steps per second
overall including 21 validation passes; 3,415 steps per second in the second iteration. Checkpoints
every 250,000 steps were written (eight files). The first 200,000 steps match `sanity_200k`
exactly (36.0% at 200,000), so the run is reproducible from the seed.

Validation (50 levels from 20000) by step, success / collision / timeout:

| Step | Success | Collision | Timeout | Mean return |
| --- | --- | --- | --- | --- |
| 100,000 | 2% | 8% | 90% | -3.50 |
| 200,000 | 36% | 42% | 22% | 0.87 |
| 300,000 | 46% | 16% | 38% | 3.54 |
| 400,000 | 40% | 18% | 42% | 2.19 |
| 500,000 | 44% | 18% | 38% | 2.93 |
| 600,000 | 42% | 14% | 44% | 2.61 |
| 700,000 | 42% | 20% | 38% | 2.38 |
| 800,000 | 46% | 22% | 32% | 3.13 |
| 900,000 | 60% | 18% | 22% | 6.33 |
| 1,000,000 | 60% | 22% | 18% | 6.34 |
| 1,100,000 | 68% | 24% | 8% | 8.01 |
| 1,200,000 | 74% | 18% | 8% | 9.36 |
| 1,300,000 | 74% | 18% | 8% | 9.52 |
| 1,400,000 | 62% | 32% | 6% | 6.38 |
| 1,500,000 | 64% | 34% | 2% | 6.77 |
| 1,600,000 | 72% | 16% | 12% | 8.94 |
| 1,700,000 | **78%** | 20% | 2% | 9.95 |
| 1,800,000 | 58% | 18% | 24% | 6.19 |
| 1,900,000 | 70% | 20% | 10% | 8.66 |
| 2,000,000 | 64% | 24% | 12% | 7.19 |
| 2,002,944 | 64% | 24% | 12% | 7.28 |

Diagnosis. The curve is flat at 40 to 46% from 300,000 to 800,000 steps, then rises to 60 to 78%
from 900,000 on; the mean of the last five passes (about 68%) is well above the plateau, so the
policy is still improving. The action standard deviation falls smoothly (0.84 at 200,000, 0.61 at
800,000, 0.46 at 1,600,000, 0.37 at the end), so exploration is narrowing, not collapsed. Timeouts
dominate the early failures and collisions the late ones (about 20% from 1,100,000 on). Consecutive
passes differ by up to 20 points (50 episodes give about plus or minus 13 points), so the single
best pass overstates the policy. Next lever, first in the prompt's order: more steps.

## model_a_v2

Command: `python scripts/train.py --run-name model_a_v2 --total-timesteps 5000000 --seed 0 --n-envs 8`.
The tuning budget is read as at most 3 configurations including the baseline, so this is
configuration 2 of 3. Only the step budget differs from `model_a_v1`, and the validation passes from
100,000 to 2,000,000 are identical to it (same seed, constant learning rate), so the first
2,000,000 steps are the baseline run again. Wall-clock 2,709 s (start 16:32:00, `model.zip` saved
17:17:09), about 1,850 steps per second overall including 51 validation passes; 20 checkpoints.

Validation (50 levels from 20000) after 2,000,000 steps:

| Step | Success | Collision | Timeout | Mean return |
| --- | --- | --- | --- | --- |
| 2,100,000 | 60% | 24% | 16% | 6.30 |
| 2,200,000 | 66% | 24% | 10% | 7.36 |
| 2,300,000 | 72% | 16% | 12% | 8.74 |
| 2,400,000 | 64% | 18% | 18% | 7.44 |
| 2,500,000 | 68% | 16% | 16% | 8.32 |
| 2,600,000 | 76% | 16% | 8% | 9.85 |
| 2,700,000 | 72% | 20% | 8% | 8.95 |
| 2,800,000 | 70% | 20% | 10% | 8.65 |
| 2,900,000 | 70% | 22% | 8% | 8.58 |
| 3,000,000 | 76% | 14% | 10% | 9.95 |
| 3,100,000 | 72% | 22% | 6% | 8.85 |
| 3,200,000 | 76% | 14% | 10% | 9.93 |
| 3,300,000 | 76% | 12% | 12% | 10.03 |
| 3,400,000 | 74% | 16% | 10% | 9.50 |
| 3,500,000 | 68% | 20% | 12% | 8.13 |
| 3,600,000 | 68% | 16% | 16% | 8.07 |
| 3,700,000 | 66% | 22% | 12% | 7.69 |
| 3,800,000 | 64% | 18% | 18% | 7.10 |
| 3,900,000 | 62% | 24% | 14% | 6.46 |
| 4,000,000 | 64% | 18% | 18% | 7.48 |
| 4,100,000 | 64% | 22% | 14% | 7.15 |
| 4,200,000 | 64% | 28% | 8% | 6.90 |
| 4,300,000 | 68% | 24% | 8% | 7.94 |
| 4,400,000 | 74% | 16% | 10% | 9.30 |
| 4,500,000 | 70% | 20% | 10% | 8.61 |
| 4,600,000 | 62% | 28% | 10% | 6.72 |
| 4,700,000 | 76% | 12% | 12% | 9.93 |
| 4,800,000 | 74% | 16% | 10% | 9.30 |
| 4,900,000 | 70% | 22% | 8% | 8.25 |
| 5,000,000 | 70% | 26% | 4% | 8.42 |
| 5,001,216 | 74% | 22% | 4% | 9.31 |

Same models on all 100 validation levels (20000 to 20099; `scripts/evaluate_policy.py`, reports kept
outside the repo):

| Model | Success | Wilson 95% | Collision | Timeout | Median steps (successes) |
| --- | --- | --- | --- | --- | --- |
| `best_model.zip` (1,700,000 steps) | 78 / 100 | 68.9% to 85.0% | 17 | 5 | 282 |
| `model.zip` (5,001,216 steps) | 72 / 100 | 62.5% to 79.9% | 19 | 9 | 279.5 |

Training statistics (stochastic policy, last rollout before each mark):

| Step | Rollout success | Episode length | Action std | Entropy loss | Approx KL |
| --- | --- | --- | --- | --- | --- |
| 1,003,520 | 0.79 | 349 | 0.54 | -1.60 | 0.0066 |
| 2,002,944 | 1.00 | 311 | 0.37 | -0.86 | 0.0102 |
| 3,002,368 | 0.90 | 329 | 0.27 | -0.21 | 0.0116 |
| 4,001,792 | 0.67 | 392 | 0.24 | 0.08 | 0.0170 |
| 5,001,216 | 0.86 | 335 | 0.20 | 0.43 | 0.0152 |

Diagnosis. More steps did not pass about 75%: validation stays between 62% and 76% from 2,000,000 to
5,000,000 with no upward trend, and the extra 3,000,000 steps never beat the 1,700,000-step model.
Collisions are the main failure (about 20%); timeouts are about 10%. The action standard deviation
keeps shrinking (0.37 to 0.20) while the per-update KL grows (0.010 to 0.015 to 0.019), so the policy
becomes more certain and its updates larger without getting better. Successful episodes reach the goal
slightly faster than the oracle (median 280 steps against 291). Next lever, second in the prompt's
order: reward normalisation through `VecNormalize`. A lower learning rate (the fourth lever) is the
more direct answer to the rising KL, but the order is kept.

## model_a_v3

Command: `python scripts/train.py --run-name model_a_v3 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize`.
Configuration 3 of 3, the last one the tuning budget allows. It differs from `model_a_v2` only by
`VecNormalize(norm_obs=False, norm_reward=True, gamma=0.99)`: rewards are normalised, observations are
not (they are already scaled to [-1, 1]). The statistics are saved as `vecnormalize.pkl`,
`best_vecnormalize.pkl` and one file per checkpoint. Wall-clock 2,716 s (start 17:27:41,
`model.zip` saved 18:12:57); 20 checkpoints.

Validation (50 levels from 20000):

| Step | Success | Collision | Timeout | Mean return |
| --- | --- | --- | --- | --- |
| 100,000 | 28% | 46% | 26% | -0.79 |
| 200,000 | 30% | 32% | 38% | -0.12 |
| 300,000 | 42% | 24% | 34% | 2.62 |
| 400,000 | 34% | 22% | 44% | 0.87 |
| 500,000 | 32% | 22% | 46% | 0.21 |
| 600,000 | 34% | 22% | 44% | 0.67 |
| 700,000 | 40% | 18% | 42% | 1.92 |
| 800,000 | 54% | 22% | 24% | 4.87 |
| 900,000 | 68% | 6% | 26% | 8.47 |
| 1,000,000 | 72% | 8% | 20% | 8.82 |
| 1,100,000 | 68% | 16% | 16% | 7.78 |
| 1,200,000 | 70% | 22% | 8% | 8.43 |
| 1,300,000 | 82% | 8% | 10% | 11.09 |
| 1,400,000 | 72% | 14% | 14% | 9.03 |
| 1,500,000 | 80% | 20% | 0% | 10.47 |
| 1,600,000 | 82% | 18% | 0% | 10.85 |
| 1,700,000 | 70% | 22% | 8% | 8.50 |
| 1,800,000 | 78% | 10% | 12% | 10.46 |
| 1,900,000 | 78% | 10% | 12% | 10.42 |
| 2,000,000 | 74% | 14% | 12% | 9.63 |
| 2,100,000 | 84% | 10% | 6% | 11.73 |
| 2,200,000 | 82% | 12% | 6% | 11.36 |
| 2,300,000 | 84% | 10% | 6% | 11.83 |
| 2,400,000 | 80% | 12% | 8% | 10.84 |
| 2,500,000 | 74% | 16% | 10% | 9.47 |
| 2,600,000 | 78% | 10% | 12% | 10.52 |
| 2,700,000 | 76% | 20% | 4% | 9.97 |
| 2,800,000 | 78% | 14% | 8% | 10.46 |
| 2,900,000 | 84% | 10% | 6% | 11.81 |
| 3,000,000 | 86% | 6% | 8% | 12.30 |
| 3,100,000 | 84% | 6% | 10% | 11.89 |
| 3,200,000 | 84% | 10% | 6% | 11.73 |
| 3,300,000 | 80% | 12% | 8% | 10.86 |
| 3,400,000 | 82% | 8% | 10% | 11.48 |
| 3,500,000 | 86% | 4% | 10% | 12.31 |
| 3,600,000 | 76% | 12% | 12% | 10.04 |
| 3,700,000 | 78% | 12% | 10% | 10.58 |
| 3,800,000 | 82% | 8% | 10% | 11.31 |
| 3,900,000 | 84% | 12% | 4% | 11.54 |
| 4,000,000 | 82% | 8% | 10% | 11.30 |
| 4,100,000 | 80% | 8% | 12% | 10.81 |
| 4,200,000 | 78% | 16% | 6% | 10.27 |
| 4,300,000 | 80% | 12% | 8% | 10.75 |
| 4,400,000 | 86% | 4% | 10% | 12.22 |
| 4,500,000 | 84% | 12% | 4% | 11.66 |
| 4,600,000 | 88% | 10% | 2% | 12.46 |
| 4,700,000 | 86% | 6% | 8% | 12.08 |
| 4,800,000 | 86% | 14% | 0% | 11.87 |
| 4,900,000 | 86% | 14% | 0% | 11.92 |
| 5,000,000 | 84% | 16% | 0% | 11.58 |
| 5,001,216 | 76% | 22% | 2% | 9.80 |

Same models on all 100 validation levels (20000 to 20099, with their saved statistics):

| Model | Success | Wilson 95% | Collision | Timeout | Median steps (successes) |
| --- | --- | --- | --- | --- | --- |
| `best_model.zip` (4,600,000 steps) | 84 / 100 | 75.6% to 89.9% | 13 | 3 | 267.5 |
| `model.zip` (5,001,216 steps) | 78 / 100 | 68.9% to 85.0% | 19 | 3 | 263.5 |

Training statistics (stochastic policy, last rollout before each mark):

| Step | Rollout success | Episode length | Action std | Entropy loss | Approx KL | Explained variance |
| --- | --- | --- | --- | --- | --- | --- |
| 1,003,520 | 1.00 | 373 | 0.57 | -1.73 | 0.0075 | 0.98 |
| 2,002,944 | 0.82 | 308 | 0.43 | -1.14 | 0.0076 | 0.98 |
| 3,002,368 | 1.00 | 289 | 0.28 | -0.27 | 0.0139 | 0.94 |
| 4,001,792 | 0.71 | 314 | 0.19 | 0.46 | 0.0146 | 0.95 |
| 5,001,216 | 0.72 | 265 | 0.15 | 0.90 | 0.0200 | 0.91 |

Comparison with `model_a_v2` over the 42 validation passes from 1,000,000 steps to the end (same
seed, same levels): mean success 80.1% against 68.9%, collisions 12.1% against 20.3%, timeouts 7.8%
against 10.8%. Reward normalisation is a real improvement (the value function's explained variance is
0.94 to 0.98 against about 0.90 in `model_a_v1`), but it does not reach the target: no single
50-level pass reached 90%, and the best model scores 84 / 100 on the full validation range, whose
Wilson interval (75.6% to 89.9%) lies below 90%.

Diagnosis. Collisions are still the main failure (13 of 16 failures for the best model). The policy
keeps sharpening (action std 0.15 at the end) while the per-update KL rises to 0.020, and validation
swings by up to 12 points between passes and drops to 76% at the very end, so later training is
not stable. Successful episodes are faster than the oracle (median 264 to 268 steps against 291),
which fits a policy that drives fast and clips obstacles on some levels. The untried levers are a
larger network (`[128, 128]`) and a lower learning rate; the rising KL and the late instability
point to the lower learning rate (or a decaying schedule) as the most likely next step. The tuning
budget (3 configurations) is used up, so the held-out evaluation was **not** run.

## model_a_v4

Command: `python scripts/train.py --run-name model_a_v4 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize --lr-schedule linear --learning-rate 3e-4 --eval-episodes 100 --eval-freq 250000`.
Phase 4B configuration 1 of 2. It differs from `model_a_v3` by the learning rate, which falls linearly
from 3e-4 to 0 over the run, and by validation: all 100 levels (20000 to 20099) every 250,000 steps
instead of 50 levels every 100,000, so the best-model pick and the numbers below are on the full
validation range. Wall-clock 3,049 s (start 10:49:52, `model.zip` saved 11:40:41); 20 checkpoints.

Validation (100 levels from 20000):

| Step | Success | Collision | Timeout | Mean return |
| --- | --- | --- | --- | --- |
| 250,000 | 56% | 23% | 21% | 5.55 |
| 500,000 | 66% | 13% | 21% | 7.79 |
| 750,000 | 68% | 12% | 20% | 8.20 |
| 1,000,000 | 69% | 14% | 17% | 8.43 |
| 1,250,000 | 68% | 20% | 12% | 8.10 |
| 1,500,000 | 73% | 20% | 7% | 9.13 |
| 1,750,000 | 69% | 23% | 8% | 8.28 |
| 2,000,000 | 81% | 15% | 4% | 10.71 |
| 2,250,000 | 77% | 14% | 9% | 10.24 |
| 2,500,000 | 79% | 15% | 6% | 10.46 |
| 2,750,000 | 73% | 18% | 9% | 9.31 |
| 3,000,000 | 78% | 15% | 7% | 10.47 |
| 3,250,000 | 82% | 10% | 8% | 11.42 |
| 3,500,000 | 78% | 16% | 6% | 10.36 |
| 3,750,000 | 75% | 18% | 7% | 9.44 |
| 4,000,000 | 77% | 19% | 4% | 9.87 |
| 4,250,000 | **84%** | 12% | 4% | 11.56 |
| 4,500,000 | 77% | 17% | 6% | 10.10 |
| 4,750,000 | 83% | 10% | 7% | 11.47 |
| 5,000,000 | 80% | 14% | 6% | 10.81 |
| 5,001,216 | 80% | 14% | 6% | 10.81 |

Same models re-run with `scripts/evaluate_policy.py` on levels 20000 to 20099 (reports kept outside the
repo; the counts match the validation passes):

| Model | Success | Wilson 95% | Collision | Timeout | Median steps (successes) |
| --- | --- | --- | --- | --- | --- |
| `best_model.zip` (4,250,000 steps) | 84 / 100 | 75.6% to 89.9% | 12 | 4 | 270 |
| `model.zip` (5,001,216 steps) | 80 / 100 | 71.1% to 86.7% | 14 | 6 | 270.5 |

Training statistics (stochastic policy, the iteration ending at each mark):

| Step | Rollout success | Episode length | Action std | Entropy loss | Approx KL | Explained variance |
| --- | --- | --- | --- | --- | --- | --- |
| 1,003,520 | 0.55 | 302 | 0.45 | -1.22 | 0.0055 | 0.90 |
| 2,002,944 | 0.87 | 285 | 0.44 | -1.20 | 0.0080 | 0.95 |
| 3,002,368 | 0.73 | 298 | 0.36 | -0.81 | 0.0070 | 0.94 |
| 4,001,792 | 0.80 | 282 | 0.34 | -0.65 | 0.0048 | 0.99 |
| 5,001,216 | 0.80 | 307 | 0.32 | -0.53 | 0.000006 | 0.94 |

Diagnosis. The decaying learning rate removed the late collapse: the per-update KL stays at or below
0.008 and goes to zero at the end, the final model (80 / 100) is 4 points below the best instead of 6
(`model_a_v3`: 78 against 84 on the same levels), and the action standard deviation ends at 0.32
against 0.15 in `model_a_v3`, so the policy is not overconfident. From 2,000,000 steps the thirteen
passes average 78.8% (standard deviation 3.2 points) and the best reaches 84%, the same as
`model_a_v3`'s best on 100 levels. The failures are systematic rather than noise: 14 of the best
model's 16 failed levels also fail for the final model, and collisions are 12 of the 16. With
validation no longer unstable and the policy not overconfident, the next change in the prompt's order
is a larger network (`--net-arch 128,128`), not the entropy coefficient.

## model_a_v5

Command: `python scripts/train.py --run-name model_a_v5 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize --lr-schedule linear --learning-rate 3e-4 --eval-episodes 100 --eval-freq 250000 --net-arch 128,128`.
Phase 4B configuration 2 of 2, the last one the budget allows. It differs from `model_a_v4` only by the
network (`[128, 128]` instead of `[64, 64]`). Wall-clock 3,048 s (start 11:46:05, `model.zip` saved
12:36:53); 20 checkpoints.

Validation (100 levels from 20000):

| Step | Success | Collision | Timeout | Mean return |
| --- | --- | --- | --- | --- |
| 250,000 | 51% | 36% | 13% | 4.00 |
| 500,000 | 58% | 31% | 11% | 5.65 |
| 750,000 | 44% | 46% | 10% | 2.29 |
| 1,000,000 | 50% | 32% | 18% | 3.58 |
| 1,250,000 | 64% | 17% | 19% | 7.10 |
| 1,500,000 | 54% | 37% | 9% | 4.57 |
| 1,750,000 | 57% | 34% | 9% | 5.48 |
| 2,000,000 | 55% | 28% | 17% | 5.38 |
| 2,250,000 | 60% | 35% | 5% | 6.04 |
| 2,500,000 | 62% | 27% | 11% | 6.77 |
| 2,750,000 | 65% | 28% | 7% | 7.30 |
| 3,000,000 | 64% | 28% | 8% | 6.92 |
| 3,250,000 | 71% | 20% | 9% | 8.73 |
| 3,500,000 | 66% | 24% | 10% | 7.59 |
| 3,750,000 | **82%** | 12% | 6% | 11.07 |
| 4,000,000 | 67% | 24% | 9% | 7.74 |
| 4,250,000 | 71% | 23% | 6% | 8.70 |
| 4,500,000 | 74% | 21% | 5% | 9.26 |
| 4,750,000 | 72% | 23% | 5% | 8.75 |
| 5,000,000 | 80% | 16% | 4% | 10.48 |
| 5,001,216 | 80% | 16% | 4% | 10.48 |

Same models re-run with `scripts/evaluate_policy.py` on levels 20000 to 20099 (counts match the
validation passes):

| Model | Success | Wilson 95% | Collision | Timeout | Median steps (successes) |
| --- | --- | --- | --- | --- | --- |
| `best_model.zip` (3,750,000 steps) | 82 / 100 | 73.3% to 88.3% | 12 | 6 | 288 |
| `model.zip` (5,001,216 steps) | 80 / 100 | 71.1% to 86.7% | 16 | 4 | 287.5 |

Training statistics (stochastic policy, the iteration ending at each mark):

| Step | Rollout success | Episode length | Action std | Entropy loss | Approx KL | Explained variance |
| --- | --- | --- | --- | --- | --- | --- |
| 1,003,520 | 0.58 | 391 | 0.58 | -1.74 | 0.0090 | 0.98 |
| 2,002,944 | 0.79 | 311 | 0.46 | -1.30 | 0.0095 | 0.92 |
| 3,002,368 | 1.00 | 304 | 0.42 | -1.11 | 0.0057 | 0.90 |
| 4,001,792 | 0.67 | 313 | 0.37 | -0.84 | 0.0048 | 0.95 |
| 5,001,216 | 0.93 | 294 | 0.35 | -0.75 | 0.000003 | 0.92 |

Diagnosis. The larger network learned more slowly and less steadily: from 2,000,000 steps its thirteen
passes average 68.4% (standard deviation 7.7 points) against 78.8% (3.2) for `model_a_v4`, collisions
stay at 20 to 28% for most of the run, and the 82% at 3,750,000 is an isolated peak (the passes either
side are 66% and 67%). Successful episodes are slower than in `model_a_v4` (median 288 steps against
270) and close to the oracle's 291. Only 10 of its 18 failed levels are among `model_a_v4`'s 16. With the
same step budget and seed, capacity did not help, which agrees with the owner's diagnosis that the
network size is not the limit. The tuning budget is used up.

## Final Model A choice

Written before any held-out level was run. The final Model A is **`model_a_v4`, `best_model.zip` at
4,250,000 steps** (with `best_vecnormalize.pkl`).

On validation levels 20000 to 20099 the best checkpoints score: `model_a_v4` 84 / 100 (12 collisions,
4 timeouts), `model_a_v3` 84 / 100 (13 collisions, 3 timeouts), `model_a_v5` 82 / 100, `model_a_v2`
78 / 100. `model_a_v3` and `model_a_v4` tie. The tie rule names the earlier checkpoint first and the
simpler configuration second; they point different ways here (`model_a_v4` is earlier, 4,250,000 against
4,600,000 steps; `model_a_v3` is simpler, without the learning-rate schedule), so the first criterion
decides. `model_a_v4` is also the only one of the two whose checkpoint was picked on all 100 levels, as
the Phase 4B plan requires (`model_a_v3` was picked on levels 20000 to 20049).

The Model B budget is therefore **5,000,000 steps** (5,001,216 actual: 8 environments, `n_steps` 512).

## smoke_b (Phase 5 Stage S)

Command: `python scripts/train.py --run-name smoke_b --total-timesteps 200000 --seed 0 --n-envs 8
--vec-normalize --lr-schedule linear --eval-episodes 100 --eval-freq 250000 --randomization on`.
`config.json` records `randomization: {scale_k: 1.0, max_redraws: 20, probe: false}`. The validation
callback builds its environment from the same `EnvConfig`, and each validation episode resets with
environment seed = level seed, so Model B is validated in its own randomized world with
deterministic parameter draws; `train.py` needed no change. Exit status 0; outputs as for Model A
(`best_model.zip`, `best_vecnormalize.pkl`, `model.zip`, `vecnormalize.pkl`, `validation.csv`).
The only validation pass (200,704 steps): 45% success, 50% collision, mean return 2.57. The folder is
named `smoke_b` so it is never mistaken for a result.

## Phase 5 dry run of evaluate_worlds.py on model_a_v4

**A dry run of the script, not a result, and not used to change any definition** (the HRP
strengths were fixed and committed before it ran). `best_model.zip` with `best_vecnormalize.pkl`,
6 workers, levels 30000 to 30999 per world and 30000 to 30499 per extra curve point:

| Setting | Success |
| --- | --- |
| D | 795 / 1000 = 79.5% |
| R (k = 1) | 762 / 1000 = 76.2% |
| E (k = 3) | 684 / 1000 = 68.4% |
| HRP | 787 / 1000 = 78.7% |
| k = 0.5 / 1.5 / 2.0 / 2.5 | 80.2% / 74.6% / 71.6% / 72.6% (500 levels each) |

6,000 episodes in 419.6 s, so the 10 models need about 70 minutes; the curve keeps 500 levels per
point (the 90-minute rule does not apply). Every episode resets with its own seed, so Stage E should reproduce
these numbers for `model_a_v4` (not checked yet).

## Phase 5 Stage T: model_a_s1 to model_a_s4, model_b_s0 to model_b_s4

Command: `python scripts/run_phase5_training.py > runs/phase5_training.log 2>&1`, which runs
`scripts/train.py --run-name <name> --total-timesteps 5000000 --seed <s> --n-envs 8 --vec-normalize
--lr-schedule linear --eval-episodes 100 --eval-freq 250000`, plus `--randomization on` for Model B.
Every `config.json` matches `model_a_v4`'s training and environment settings apart from the run name,
the seed and the randomization. The training, environment and evaluation code did not change between
the first run (commit `6609c15`) and the last (`ad86b0b`).

All nine runs are healthy: exit status 0, 5,001,216 steps, `model.zip`, `best_model.zip`,
`best_vecnormalize.pkl` and `vecnormalize.pkl` present, and 21 validation rows (every 250,000 steps
plus the final model). Validation is on all 100 levels 20000 to 20099, in each model's own training
world. Wall-clock is the time `run_phase5_training.py` reports per run. `model_a_s1` to `model_b_s1`
ran on 2026-11-21. `model_b_s2` to `model_b_s4` ran on 2026-12-05. `model_b_s2` was retrained from
scratch after the laptop slept during the first attempt. That attempt was deleted and produced no
result.

| Run | Seed | Best checkpoint | Best validation | Final validation | Wall-clock |
| --- | --- | --- | --- | --- | --- |
| `model_a_s1` | 1 | 3,500,000 | 74% | 68% | 3,165 s |
| `model_a_s2` | 2 | 4,750,000 | 86% | 84% | 3,055 s |
| `model_a_s3` | 3 | 4,750,000 | 85% | 85% | 3,117 s |
| `model_a_s4` | 4 | 4,500,000 | 74% | 74% | 3,743 s |
| `model_b_s0` | 0 | 5,000,000 | 71% | 71% | 3,944 s |
| `model_b_s1` | 1 | 3,500,000 | 70% | 65% | 3,463 s |
| `model_b_s2` | 2 | 5,000,000 | 84% | 84% | 2,583 s |
| `model_b_s3` | 3 | 5,000,000 | 60% | 60% | 2,725 s |
| `model_b_s4` | 4 | 3,750,000 | 66% | 64% | 2,627 s |

These are selection scores on validation levels in each model's own training world. They are not the Phase 5
result and are not comparable between the groups, because Model B is validated in the randomized world.
