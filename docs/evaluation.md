# Evaluation definitions

**DRAFT: awaiting owner approval**

The source proposal used the terms below without defining them. Everything here is a
proposal. No evaluation code exists or should be written until it is approved.

## D / R / E worlds

| Letter | Name | Proposal |
| --- | --- | --- |
| D | Default | The nominal parameters that Model A trains on. |
| R | Randomized | Parameters sampled inside the training ranges. This is what Model B sees in training. |
| E | Extrapolated | Parameters scaled beyond the training ranges, plus the held-out reality proxy (HRP) effects that are absent from the parameter registry, such as an unmodeled wind force or motor vibration. |

The HRP is not just another randomized setting: its effects are never in the registry, so
no training run can have sampled them.

## Scores

**Reality Gap Score** = (success rate in D − success rate in HRP) / success rate in D.
Lower is better. It is undefined when the success rate in D is 0, and how to handle that
case is an open question.

**Extrapolation AUC** = the area under the success-rate curve as the range scale `k` goes
from 0 (nominal parameters) up to a maximum, normalized to the range 0 to 1. Higher is
better. The maximum `k` and the number of points on the curve are still to be chosen.

## Significance

Success criterion 3 asks for a statistically significant improvement of Model B over
Model A in the held-out world. Proposal:

- At least 10 independent training seeds per model.
- A one-sided Mann-Whitney U test at the 0.05 level.
- A bootstrap 95% confidence interval on the difference, and an effect size.

The seed ranges used to test the trained policies are in `docs/seeds.md`.

## Open questions for the owner

- Do you approve the D, R and E definitions above?
- What maximum `k` and how many points define the Extrapolation AUC curve?
- What is the Phase 4 success-rate target that Model A must reach on nominal levels?
