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

## sanity_200k

Validation success by step: 25,000: 0%; 50,000: 12%; 75,000: 4%; 100,000: 2%; 125,000: 26%;
150,000: 36%; 175,000: 34%; 200,000: 36%; 200,704 (final): 36%. Success is above zero and rising
over the run, with a dip between 50,000 and 100,000.

Speed: 2,601 to 3,039 environment steps per second in iterations 2 to 6 (4,096 steps each, before
the first validation pass); 763 steps per second over the whole run, because each of the nine
50-episode validation passes takes about 20 s (an estimate: the time left over after 200,704 steps
at about 2,600 steps per second). The 200,000 requested steps round up to 49 iterations of 4,096.
