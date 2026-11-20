# Model A

**The 90% goal was not met.** Model A solves **808 of 1,000 held-out levels (80.8%, Wilson 95% interval
78.2% to 83.1%)** on seeds 10000 to 10999, nominal parameters. By the owner's decision Model A is accepted
at this figure. The numbers are in `docs/model_a.json`; `scripts/evaluate_policy.py` exited with status 1
because the result is below its 0.90 target, as expected.

## Chosen run

- Run `model_a_v4`, checkpoint `best_model.zip` at 4,250,000 steps, with `best_vecnormalize.pkl`
  (reward normalisation only). Choice and reasons: `docs/training_log.md`, "Final Model A choice",
  written before the held-out run.
- Configuration: PPO `MlpPolicy` `[64, 64]`, 8 environments, `n_steps` 512, batch 256, 10 epochs,
  learning rate 3e-4 falling linearly to 0 over 5,000,000 steps, gamma 0.99, GAE lambda 0.95, clip 0.2,
  entropy 0.0, `VecNormalize(norm_obs=False, norm_reward=True)`, randomization off.
- Seeds: training seed 0 (vector environment `i` seeded `0 + i`, torch and numpy seeded 0); validation
  levels 20000 to 20099; held-out levels 10000 to 10999, used once. Code at commit `d549b2c`.
- Command: `python scripts/train.py --run-name model_a_v4 --total-timesteps 5000000 --seed 0 --n-envs 8 --vec-normalize --lr-schedule linear --learning-rate 3e-4 --eval-episodes 100 --eval-freq 250000`.

## Results

| Measure | Value |
| --- | --- |
| Held-out success | 808 / 1000 = 80.8% (Wilson 95%: 78.2% to 83.1%) |
| Failure mix | 154 collisions (15.4%), 38 timeouts (3.8%) |
| Validation success, same checkpoint | 84 / 100 (75.6% to 89.9%) |
| Median steps to goal, successes | 269.5 (oracle: 291) |
| Training time, this run | 3,049 s wall-clock for 5,001,216 steps |
| Training speed, this run | about 1,640 environment steps per second overall, including 21 validation passes of 100 episodes |
| Training time, all Phase 4 runs | 13,022 s (`sanity_200k`, `model_a_v1` to `model_a_v5`) |
| Held-out evaluation time | 222.6 s for 1,000 episodes |
| **Model B budget** | **5,000,000 steps** (5,001,216 actual), the step count of this run |

Oracle for reference (`docs/solvability.md`, same held-out seeds): 100.0% solved in physics, median
291 steps to goal, mean return 15.05 on solved levels. The levels are solvable; the gap is the policy's.

Selection note: the checkpoint was picked on the validation levels, so its validation score (84%) is
optimistic. The held-out figure (80.8%) is the unbiased one, and it lies inside the validation
interval.

Why the goal was missed: five configurations (`docs/training_log.md`) plateaued between 78 and 84 /
100 on validation. Collisions are the main failure (154 of 192 held-out failures); successful episodes
reach the goal faster than the oracle, which fits a policy that drives fast and clips obstacles on some
levels. Reward normalisation raised validation success and the decaying learning rate stabilised
late training; more steps alone and a larger network (`[128, 128]`) did not help.

Machine: AMD64 Family 25 Model 80 (Ryzen 5 5600H), 12 logical CPUs, Windows 11. Software: Python
3.11.18, torch 2.14.1, stable-baselines3 2.9.2, gymnasium 1.3.0, pybullet 3.2.5, numpy 2.4.6,
tensorboard 2.21.0.

## Held-out report (output of `scripts/evaluate_policy.py`)

Generated 2026-11-20. Model `runs/model_a_v4/best_model.zip`, nominal parameters (randomization off), deterministic policy, one episode per level. VecNormalize statistics `runs/model_a_v4/best_vecnormalize.pkl`.

| Measure | Value |
| --- | --- |
| Levels | 1000 (seeds 10000 to 10999) |
| **Success** | **808 / 1000 = 80.8%** (target 90%: FAIL) |
| Success, Wilson 95% interval | 78.2% to 83.1% |
| Collisions | 154 (15.4%) |
| Timeouts | 38 (3.8%) |
| Mean return, all episodes | 10.77 |
| Mean return, successes | 15.26 |
| Median steps to goal, successes | 269.5 (9.0 s simulated) |
| Wall-clock time | 222.6 s |
| Machine | AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, 12 logical CPUs, Windows-10-10.0.26300-SP0 |
| Software | python 3.11.18, pybullet 3.2.5, gymnasium 1.3.0, numpy 2.4.6, torch 2.14.1, stable-baselines3 2.9.2, tensorboard 2.21.0 |

Oracle, for reference (`docs/solvability.md`):

- Oracle solved in physics: 100.0% (threshold 99%: PASS)
- Median steps to goal: 291 (9.7 s simulated)
- Mean return, solved episodes: 15.05
