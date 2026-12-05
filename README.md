# SYNTHAX

A headless 3D physics engine for testing how well Reinforcement Learning agents
handle conditions they were not trained on. It is a Python library. It runs on a
laptop CPU with no GPU.

- [SYNOPSIS.md](SYNOPSIS.md): what the project is and why it exists.
- [ROADMAP.md](ROADMAP.md): phases, exit criteria and repository layout.

## Status

Phase 1 (engine core) is done: headless PyBullet world, seeded level generation,
planar robot control, raycast sensing, and tests.

Phase 2 (Gymnasium bridge) is done: the `Synthax-v0` environment with
force-based actuation (mass and friction affect motion), guaranteed-solvable
levels, and a scripted oracle that solved 100% of held-out levels in physics
([docs/solvability.md](docs/solvability.md); regenerate with
`python scripts/solvability_report.py`). See [ROADMAP.md](ROADMAP.md).

Phase 3 (domain randomization) is done: a parameter registry with training ranges and
hard limits, a seeded per-episode sampler with a validity guard, mass, friction and wheel
radius in the physics, command delay and backlash, and LiDAR noise and dropout. The oracle
still solves 100% of held-out levels with randomized parameters
([docs/solvability_randomized.md](docs/solvability_randomized.md)).

Phase 5 (Model A fixed against Model B randomized, 5 training seeds each, worlds D, R, E and HRP)
is done, tagged `phase5-results`. Success in HRP: Model B 67.9% against Model A 77.0% (5 vs 5
training seeds); B is not significantly better than A at the 0.05 level (one-sided exact
permutation p = 0.9524, difference -9.0%, bootstrap 95% interval -17.6% to +0.9%, Cliff's delta
-0.60). **Success criterion 3 is not met.** See [docs/report.md](docs/report.md).

## Setup

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

On Windows, PyBullet has no prebuilt wheel on PyPI, and `pip install` compiles it
(this needs the Windows SDK). The simpler route is conda-forge:

```bash
micromamba create -n synthax -c conda-forge python=3.11 pybullet gymnasium numpy pytest
micromamba activate synthax
pip install -e . --no-deps
```

## Run the tests

```bash
pytest
```

## Measure throughput

```bash
python scripts/benchmark.py --steps 20000
```

Record results in `docs/benchmarks.md`. The Phase 1 target is at least 1,000
physics steps per second with raycasts enabled.

## Environment example

```python
import gymnasium as gym
import synthax  # registers Synthax-v0

env = gym.make("Synthax-v0")
obs, info = env.reset(seed=0, options={"level_seed": 3})  # level_seed is optional
for _ in range(100):
    obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
    if terminated or truncated:
        break
env.close()
```

The action is the normalized left and right wheel speed. The observation is a
23-value float32 vector; its layout is in the `SynthaxEnv` docstring.

## Domain randomization example

```python
import gymnasium as gym
import synthax  # registers Synthax-v0
from synthax.env import EnvConfig
from synthax.randomization import RandomizationConfig

config = EnvConfig(randomization=RandomizationConfig(scale_k=1.0))  # None (default) = off
env = gym.make("Synthax-v0", config=config)
obs, info = env.reset(seed=0)
print(info["domain_params"])  # mass, friction, wheel radius, delay, backlash, LiDAR noise, ...
print(info["param_rejections"])  # draws the validity guard rejected before this one

# Force one world, for example for evaluation (a dict overrides the nominal values it names):
obs, info = env.reset(options={"params": {"mass": 2.0, "lateral_friction": 0.4}})
```

The parameters and their bounds are in `src/synthax/randomization/registry.py`. `scale_k`
scales the ranges: 0 is nominal only, 1 is the training range, above 1 widens it up to the
hard limits. Each draw passes a validity guard (`src/synthax/randomization/guard.py`) that
rejects and logs sets the robot cannot drive; `RandomizationConfig(probe=True)` adds a short
physics probe to that check. The random streams are described in [docs/seeds.md](docs/seeds.md).

Check the registry and the guard with `python scripts/corner_sweep.py` (every corner of the
parameter box, at the training range and at the hard limits, plus 1000 random draws), and the
oracle under randomization with `python scripts/solvability_report.py --params randomized`.

## Train Model A

Model A is a PPO agent (Stable-Baselines3) trained with randomization off. Training code is in
`scripts/`; the library in `src/synthax` does not import torch.

Install torch and Stable-Baselines3 next to the setup above. With pip: `pip install -e ".[train]"`.
On Windows with the conda route:

```bash
micromamba install -n synthax -c conda-forge pytorch stable-baselines3 tensorboard
```

Train (2,000,000 steps, 8 environments; the run goes to `runs/model_a/`, which git ignores):

```bash
python scripts/train.py --run-name model_a --total-timesteps 2000000 --seed 0
```

Options: `--n-envs`, `--randomization off|on` (`on` is the default registry at `k = 1`, for Phase 5),
`--resume` (continue from the newest checkpoint), `--vec-normalize` (normalise rewards with
`VecNormalize`; the statistics are saved as `vecnormalize.pkl` and `best_vecnormalize.pkl`),
`--learning-rate` (default 3e-4), `--lr-schedule constant|linear` (`linear` decays the learning rate
to 0 over `--total-timesteps`), `--net-arch` (hidden layers, default `64,64`), `--ent-coef` (default
0.0), `--eval-episodes` (validation levels from 20000, default 50) and `--eval-freq` (steps between
validation passes, default 100,000). All are saved in `config.json`. The run folder holds `config.json` (every setting,
seed, package version and the commit), `tb/` (view with `tensorboard --logdir runs/model_a/tb`),
`checkpoints/`, `validation.csv`, `best_model.zip` (best on validation levels 20000 to 20049),
`model.zip` and `train.log`.

Evaluate on held-out levels, one deterministic episode per level (exit status 1 below `--target`, default 0.90):

```bash
python scripts/evaluate_policy.py --model runs/model_a/best_model.zip --seeds 1000 \
    --start-seed 10000 --out docs/model_a.md --json
```

For a run trained with `--vec-normalize`, add `--vecnormalize runs/model_a/best_vecnormalize.pkl`.

Run the held-out evaluation once per final model; tune on the validation seeds only
([docs/seeds.md](docs/seeds.md)). Runs are logged in [docs/training_log.md](docs/training_log.md).

## Phase 5: Model A against Model B

The definitions (worlds D, R, E, HRP, the extrapolation curve, the scores and the test) are in
[docs/evaluation.md](docs/evaluation.md); the torch-free code is `synthax.eval`. The HRP world adds
hidden effects that are not in the registry: `EnvConfig(hidden_effects=HiddenEffects(...))`
(`synthax.actuators`), off by default.

Train the nine missing models one after another (Model A seeds 1 to 4, Model B seeds 0 to 4; the
existing `model_a_v4` is Model A seed 0). Finished runs are skipped and interrupted ones resumed:

```bash
python scripts/run_phase5_training.py > runs/phase5_training.log 2>&1
```

Evaluate each model in every world on levels 30000 to 30999 (writes `runs/<name>/worlds.json`):

```bash
python scripts/evaluate_worlds.py --model runs/model_a_v4/best_model.zip \
    --vecnormalize runs/model_a_v4/best_vecnormalize.pkl --workers 6
```

Write the report card (`docs/report.md`, `docs/report.json`, and the terminal):

```bash
python scripts/phase5_report.py
```

Check the HRP world with the oracle: `python scripts/solvability_report.py --params hrp`.

## Scenes

A scene is a JSON file that describes one arena: obstacles, the ego vehicle and its goal, scripted
actors and paths. The format is in [docs/scene_format.md](docs/scene_format.md) and the simulator in
[docs/scene_platform.md](docs/scene_platform.md). Check a file:

```bash
python -m synthax.scene validate scenes/corridor.json
```

Drive `scenes/two_rooms.json` with the scene oracle while two scripted actors cross its path (prints a
text trace and writes `runs/scene_demo_trace.json`, or the file given with `--out`):

```bash
python scripts/scene_demo.py
```

Scene level seeds use their own ranges ([docs/seeds_scenes.md](docs/seeds_scenes.md)).

## Junction

A car at a road junction with other cars (traffic levels 0 to 3). The scenario, the car model, the
environment contract and the oracle results are in [docs/junction.md](docs/junction.md).

```python
import gymnasium as gym
import synthax.sim  # registers Synthax-Junction-v0

env = gym.make("Synthax-Junction-v0")
obs, info = env.reset(seed=0)
env.close()
```

Run the scripted oracle on a few levels and write a Markdown report (the full run in
[docs/junction_oracle.md](docs/junction_oracle.md) uses 100 seeds per level):

```bash
python scripts/run_junction_oracle.py --first 40000 --count 1 --levels 0 --workers 1 --out junction_check.md
```

Training and evaluation scripts are `scripts/train_junction.py` and `scripts/evaluate_junction.py`.

## Quick example

```python
from synthax.engine import World, generate_level

level = generate_level(seed=0)
with World() as world:
    world.load(level)
    for _ in range(240):
        world.drive(speed=0.5, turn_rate=0.0)   # forward 0.5 m/s
        world.step()
    print(world.robot_pose())
    print(world.raycast(num_beams=16, max_range=6.0))
```
