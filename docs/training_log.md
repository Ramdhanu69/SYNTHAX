# Training log

One row per training run, failures included. Run folders (`runs/<name>/`, git-ignored) hold the
full `config.json`, `train.log`, `validation.csv` and TensorBoard files. Validation success is on
levels 20000 to 20049 (`docs/seeds.md`), deterministic policy. Held-out success (levels 10000 to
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
