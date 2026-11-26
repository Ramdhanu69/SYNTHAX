# Seed convention

Three different seeds exist. Do not reuse one number for more than one of them.

| Seed | What it controls | Where it enters |
| --- | --- | --- |
| **Level seed** | The arena layout: obstacle boxes, start pose and goal. One level seed gives exactly one level. | `generate_level(seed)`, or `env.reset(options={"level_seed": n})` |
| **Environment seed** | The environment's own random generator (`env.np_random`). When no `level_seed` option is given, the next level seed is drawn from it, so the same environment seed gives the same sequence of levels. | `env.reset(seed=n)` |
| **Training seed** | The learning algorithm: network initialisation, action sampling, minibatch order. | The training library's `seed` argument (Phase 4 onward) |

## Random streams inside the environment

`reset(seed=n)` creates the streams below from the one environment seed; `reset()` without
a seed continues them. Each has its own generator, so using one never moves another.

| Stream | Generator | What it draws |
| --- | --- | --- |
| Level | `env.np_random` (Gymnasium's generator for seed `n`) | The next level seed, when no `level_seed` option is given. Exactly the Phase 2 call, one `integers` per reset. |
| Parameters | `np.random.default_rng(SeedSequence(n).spawn(1)[0])` | Per reset: the `DomainParams` (only if `EnvConfig.randomization` is set; one full set per draw, including every draw the validity guard rejects), then one integer, the noise seed. |
| Sensor noise | `np.random.default_rng(noise seed)`, new every episode | LiDAR noise and dropout, one draw per beam per observation, only for effects whose parameter is above zero. |

Consequences:

- The level sequence for an environment seed is the same with randomization on or off.
- The same environment seed gives the same sequence of levels, parameters and noise.
- The noise seed is drawn on every reset, also when randomization is off or parameters are
  forced with `options["params"]`, so forcing one episode does not change the later ones.
- With randomization off, the parameters are the nominal ones and nothing is drawn from the
  noise stream, so behaviour is identical to Phase 2 (`tests/golden_phase2.json`).

## Level seed ranges

| Range | Use |
| --- | --- |
| 0 to 999 | Development: building, debugging and tuning the oracle and the environment. |
| 10000 and above | Held-out test seeds. Never tune on them. The solvability report uses 10000 to 10999. |
| 20000 to 20099 | Validation seeds for training and tuning (Phase 4). `scripts/train.py` evaluates on the first 50 (20000 to 20049) every 100,000 steps to pick `best_model.zip`. Not for final numbers. |
| 30000 to 30999 | Phase 5 final evaluation (Model A against Model B, all worlds). Used only by `scripts/evaluate_worlds.py`; the extrapolation curve uses 30000 to 30499. Never tune or select on them. |
| 100000 and above | Reserved; not used. |

Scenes and the junction use their own ranges, listed in [docs/seeds_scenes.md](seeds_scenes.md):

| Range | Use |
| --- | --- |
| 40000 to 40999 | Scenes and junction: development. |
| 50000 to 50099 | Scenes and junction: validation. |
| 60000 to 60999 | Scenes and junction: held-out. Never tune on them. |

## Rules

- Every random draw uses a seeded `numpy.random.Generator`. There is no global RNG.
- The same level seed, environment seed and actions give the same trajectory.
- A report states which seed range it used.
- Report numbers from held-out or evaluation seeds only. Numbers from development seeds
  are for debugging.
- Phase 5 uses 5 independent training seeds per model (0 to 4) for the significance test
  (owner decision, see `docs/evaluation.md`).
- Held-out seeds 10000 to 10999 were used once for Model A's evaluation (Phase 4) and are
  not used in Phase 5.

## Known gap

When `reset()` is called without a `level_seed`, the environment draws one uniformly from
0 to 2^31 - 2. That range includes the development, held-out and evaluation ranges above,
so a random draw could land in one by chance (about 5 in 10^7 per draw for the
1,000-seed held-out block). For a strict split, pass `options={"level_seed": n}` with `n` from the intended
range.
