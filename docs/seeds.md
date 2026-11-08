# Seed convention

Three different seeds exist. Do not reuse one number for more than one of them.

| Seed | What it controls | Where it enters |
| --- | --- | --- |
| **Level seed** | The arena layout: obstacle boxes, start pose and goal. One level seed gives exactly one level. | `generate_level(seed)`, or `env.reset(options={"level_seed": n})` |
| **Environment seed** | The environment's own random generator (`env.np_random`). When no `level_seed` option is given, the next level seed is drawn from it, so the same environment seed gives the same sequence of levels. | `env.reset(seed=n)` |
| **Training seed** | The learning algorithm: network initialisation, action sampling, minibatch order. | The training library's `seed` argument (Phase 4 onward) |

## Level seed ranges

| Range | Use |
| --- | --- |
| 0 to 999 | Development: building, debugging and tuning the oracle and the environment. |
| 10000 and above | Held-out test seeds. Never tune on them. The solvability report uses 10000 to 10999. |
| 100000 and above | Evaluation seeds for the final robustness comparison. |

## Rules

- Every random draw uses a seeded `numpy.random.Generator`. There is no global RNG.
- The same level seed, environment seed and actions give the same trajectory.
- A report states which seed range it used.
- Report numbers from held-out or evaluation seeds only. Numbers from development seeds
  are for debugging.
- At least 10 independent training seeds per model are needed for the significance test
  (see `docs/evaluation.md`, draft).

## Known gap

When `reset()` is called without a `level_seed`, the environment draws one uniformly from
0 to 2^31 - 2. That range includes the development, held-out and evaluation ranges above,
so a random draw could land in one by chance (about 5 in 10^7 per draw for the
1,000-seed held-out block). For a strict split, pass `options={"level_seed": n}` with `n` from the intended
range.
