# Evaluation definitions

Approved by the owner on 2026-11-21. These definitions, the primary metric and the world
strengths are fixed before any Model B or new Model A is evaluated. Any later change is
recorded in `docs/HANDOFF.md` with its reason and stated in the report.

## Models and seeds

| Item | Decision |
| --- | --- |
| Model A | PPO `[64, 64]`, 8 environments, `n_steps` 512, batch 256, 10 epochs, learning rate 3e-4 decaying linearly to 0, reward-only VecNormalize, entropy 0, randomization off, 5,000,000 steps (the `model_a_v4` configuration). |
| Model B | Exactly the same, with randomization on (default registry at `k = 1`). |
| Training seeds | 5 per model (0 to 4): `model_a_v4` (seed 0), `model_a_s1` to `model_a_s4`, `model_b_s0` to `model_b_s4`. |
| Checkpoint selection | Best checkpoint on all 100 validation levels (20000 to 20099), every 250,000 steps, in the model's own training world: Model A nominal, Model B randomized at `k = 1` with parameters drawn deterministically from the level seed. |
| Evaluation levels | 30000 to 30999, used only by the Phase 5 final evaluation. One deterministic episode per level. |

## Worlds

| Letter | Name | Definition |
| --- | --- | --- |
| D | Default | Nominal parameters, no hidden effects. Same as `k = 0`. |
| R | Randomized | Parameters sampled from the registry at `k = 1` (the training range). |
| E | Extrapolated | Parameters sampled at `k = 3`. Hard limits still clip. No extra guard (the analytic rules cannot reject a set inside the hard limits; the corner sweep found none). |
| HRP | Held-out reality proxy | Nominal parameters plus hidden effects that are not in the registry and that no training run can sample (below). |

In every world the environment seed equals the level seed, so the parameter draws (and the
hidden-effect draws) are a deterministic function of the level seed and the world. **Both
models face identical episodes.** The same level seed gives the same underlying uniform draws
at every `k`, so the worlds R, E and the curve points share their random numbers.

### HRP hidden effects

- **Wind**: a horizontal force on the robot body. Direction drawn per episode, uniform in
  [0, 2 pi). Magnitude `wind_fraction * MAX_DRIVE_FORCE * (1 + gust_amplitude * sin(2 pi t /
  gust_period + phase))`, phase drawn per episode.
- **Motor vibration**: zero-mean Gaussian noise added to each normalized wheel command after
  backlash, every control step, standard deviation `vibration_std`.

Starting strengths: `wind_fraction` 0.25, `gust_amplitude` 0.5, `gust_period` 5 s,
`vibration_std` 0.15. The strengths may be adjusted with the scripted oracle only, never a
trained model: the oracle must still solve at least 90% of HRP levels, and the effect must be
measurable in the oracle's steps or collision rate. The final strengths and the oracle numbers
are recorded below before any policy is evaluated.

**Final strengths (fixed 2026-11-21, before any policy was evaluated): the starting values,
unchanged**: `wind_fraction` 0.25 (2.5 N mean, 1.25 to 3.75 N with the gust), `gust_amplitude`
0.5, `gust_period` 5 s, `vibration_std` 0.15 (`synthax.eval.HRP_EFFECTS`). Oracle check on
development levels 0 to 999 (`scripts/solvability_report.py --params hrp --start-seed 0`), against
the same levels at nominal:

| Oracle, levels 0 to 999 | Nominal | HRP |
| --- | --- | --- |
| Solved | 1000 / 1000 | 1000 / 1000 |
| Collisions / timeouts | 0 / 0 | 0 / 0 |
| Median steps to goal | 286 | 325.5 (+14%) |
| Mean return, solved | 15.05 | 14.76 |

The world stays solvable (100%, above the 90% floor) and the effect is real: the oracle needs a
median 39.5 more control steps (1.3 s) per level, because it must correct for the drift. The
collision rate does not move, since the oracle plans with up to 0.2 m more wall clearance than the generator and tracks
its path from the true state. No stronger setting was tried, so the strengths were not tuned.

## Extrapolation curve

`k` from 0 to 3 in steps of 0.5 (7 points). `k = 0` is world D and `k = 1` is the training
range. Each point uses levels 30000 to 30499. If evaluating all 10 models would take more than
about 90 minutes, the curve drops to 300 levels per point; that change is recorded before any
result exists.

## Scores

**Reality Gap Score** = (success rate in D − success rate in HRP) / success rate in D. Lower
is better. Reported as "n/a" when the success rate in D is 0.

**Extrapolation AUC** = the trapezoid area under the success-rate curve over the 7 `k` points,
divided by the `k` span (3), so it lies in 0 to 1. Higher is better.

## Primary metric and significance

**Primary metric: success rate in the HRP world**, compared across the 5 training seeds of each
model. Secondary: Reality Gap Score, Extrapolation AUC, success in E and in R (and in D).

Success criterion 3 asks for a statistically significant improvement of Model B over Model A
in the held-out world. Test, on the per-seed metric:

- One-sided exact permutation test of the Mann-Whitney U statistic (Model B better than
  Model A) at the 0.05 level. With 5 against 5 there are 252 splits, so the smallest
  possible p is 1/252, about 0.004.
- A bootstrap 95% confidence interval on the difference of means over training seeds.
- Cliff's delta as the effect size.

The p-value, interval and delta are reported whatever they are. A null or negative result is
reported as such.

**Honesty note**: Model A seed 0 (`model_a_v4`) was the configuration tuned on, which favours
Model A slightly. The report says so.

The seed ranges are in `docs/seeds.md`.
