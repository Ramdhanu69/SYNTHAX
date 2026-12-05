# Phase 5 report: Model A against Model B

## Primary result

Success in HRP: Model B 67.9% against Model A 77.0% (5 vs 5 training seeds); B is not significantly better than A at the 0.05 level (one-sided exact permutation p = 0.9524, difference -9.0%, bootstrap 95% interval -17.6% to +0.9%, Cliff's delta -0.60).

## Per model

| Model | Group | D | R | E | HRP | RGS | AUC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| model_a_v4 | A | 79.5% | 76.2% | 68.4% | 78.7% | 0.010 | 0.754 |
| model_a_s1 | A | 68.2% | 66.8% | 61.0% | 70.1% | -0.028 | 0.675 |
| model_a_s2 | A | 83.3% | 78.1% | 70.4% | 84.0% | -0.008 | 0.769 |
| model_a_s3 | A | 82.0% | 75.0% | 65.2% | 82.5% | -0.006 | 0.746 |
| model_a_s4 | A | 70.2% | 67.9% | 61.5% | 69.5% | 0.010 | 0.686 |
| model_b_s0 | B | 65.6% | 69.8% | 66.1% | 67.5% | -0.029 | 0.697 |
| model_b_s1 | B | 64.7% | 67.2% | 64.7% | 64.9% | -0.003 | 0.665 |
| model_b_s2 | B | 82.7% | 83.2% | 81.0% | 84.5% | -0.022 | 0.823 |
| model_b_s3 | B | 64.2% | 63.6% | 58.3% | 64.6% | -0.006 | 0.641 |
| model_b_s4 | B | 59.4% | 61.3% | 58.2% | 58.2% | 0.020 | 0.615 |

## Group means (bootstrap 95% interval over training seeds)

| Metric | Model A | Model B |
| --- | --- | --- |
| HRP | 77.0% (71.6% to 82.3%) | 67.9% (61.4% to 76.7%) |
| RGS | -0.004 (-0.016 to 0.007) | -0.008 (-0.022 to 0.007) |
| AUC | 0.726 (0.694 to 0.759) | 0.688 (0.635 to 0.760) |
| E | 65.3% (62.0% to 68.6%) | 65.7% (59.5% to 73.5%) |
| R | 72.8% (68.9% to 76.7%) | 69.0% (63.4% to 76.6%) |
| D | 76.6% (71.3% to 82.0%) | 67.3% (61.7% to 75.5%) |

## Extrapolation curve (mean success over training seeds)

| k | Model A | Model B |
| --- | --- | --- |
| 0 | 78.4% | 69.0% |
| 0.5 | 77.7% | 70.4% |
| 1 | 74.5% | 69.8% |
| 1.5 | 72.8% | 69.4% |
| 2 | 69.1% | 68.0% |
| 2.5 | 68.8% | 67.2% |
| 3 | 67.2% | 67.2% |

## Tests (one-sided, B better; difference is B - A)

| Metric | Better | p | Difference (95% interval) | Cliff's delta | p < 0.05 |
| --- | --- | --- | --- | --- | --- |
| HRP | higher | 0.9524 | -9.0% (-17.6% to +0.9%) | -0.60 | no |
| RGS | lower | 0.4206 | -0.004 (-0.023 to +0.017) | -0.12 | no |
| AUC | higher | 0.8889 | -0.038 (-0.102 to +0.039) | -0.44 | no |
| E | higher | 0.7262 | +0.4% (-6.7% to +8.9%) | -0.20 | no |
| R | higher | 0.8452 | -3.8% (-10.8% to +4.5%) | -0.36 | no |
| D | higher | 0.9722 | -9.3% (-17.4% to +0.0%) | -0.68 | no |

## Setup

Generated 2026-12-05 by `scripts/phase5_report.py`. Worlds D, R, E, HRP on levels 30000 to 30999; extra curve points on 30000 to 30499; environment seed = level seed, so both models face identical episodes. HRP effects: {'wind_fraction': 0.25, 'gust_amplitude': 0.5, 'gust_period': 5.0, 'vibration_std': 0.15}. Definitions: `docs/evaluation.md`.

Honesty note: Model A seed 0 (`model_a_v4`) is the configuration that was tuned on, which favours Model A slightly.

Machine: AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, 12 logical CPUs, Windows-10-10.0.26300-SP0. Software: python 3.11.18, pybullet 3.2.5, gymnasium 1.3.0, numpy 2.4.6, torch 2.14.1, stable-baselines3 2.9.2, tensorboard 2.21.0.

## Conclusion

**Success criterion 3 is not met.** In the held-out reality proxy (HRP), Model B (domain randomization)
succeeds on 67.9% of levels on average over its five training seeds, against 77.0% for Model A (fixed
parameters). The pre-registered one-sided exact permutation test (Mann-Whitney U, B better than A) gives
p = 0.9524 (240 of the 252 splits, that is 20/21). The difference of means is -9.0 points, with a bootstrap
95% interval of -17.6 to +0.9 points. Cliff's delta is -0.60: in 20 of the 25 seed pairs Model A is ahead.
Model B is not significantly better than Model A in HRP. The point estimate goes the other way. This
one-sided test cannot show whether Model A is significantly better, and no other test was pre-registered.

By world, Model B did not beat Model A in HRP (-9.0 points), in R (-3.8 points, p = 0.8452) or in D
(-9.3 points, p = 0.9722). In E, the two models are level (+0.4 points, p = 0.7262, Cliff's delta -0.20).
The lower success in D (67.3% against 76.6%) is a cost of randomization on the nominal world.
The extrapolation curve shows the trade: Model A falls from 78.4% at k = 0 to 67.2% at k = 3 (-11.2
points), while Model B stays almost flat, from 69.0% to 67.2% (-1.8 points). The curves meet at k = 3, and
Model B is never above Model A. The Extrapolation AUC is 0.726 for Model A and 0.688 for Model B
(p = 0.8889). The Reality Gap Score is near zero for both models (-0.004 and -0.008, p = 0.4206).

Model B varies more between seeds. `model_b_s2` is the best model of all ten (HRP 84.5%, AUC 0.823).
The other four Model B seeds (58.2% to 67.5% in HRP) are below every Model A seed (69.5% to 84.0%).

Honesty note: Model A seed 0 (`model_a_v4`) is the configuration that was tuned on, which favours
Model A slightly. Removing it would not change the direction: the other four Model A seeds average
76.5% in HRP.

## Limitations

HRP may be too mild for the trained policies. In the Stage S dry run, `model_a_v4` scored D 79.5% against
HRP 78.7%. In this evaluation both groups do slightly better in HRP than in D (Model A 77.0% against
76.6%, Model B 67.9% against 67.3%), so the hidden effects barely test robustness and the primary metric
mostly measures nominal skill. The HRP strengths were fixed before any policy was evaluated and were not
changed. Other limits: only five training seeds per model, one navigation task, two simple hidden effects
(wind and motor vibration), and checkpoints chosen on validation levels in each model's own training
world (randomized for Model B). The 5,000,000-step budget was set by Model A's tuning and may favour the
easier, fixed-parameter task.
