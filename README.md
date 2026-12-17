# SYNTHAX

SYNTHAX is a headless PyBullet and Gymnasium engine, written as a Python library, for measuring how well
Reinforcement Learning agents cope when the world changes (domain shift). It runs on a laptop CPU with no
GPU. A desktop app on top of it lets you watch cars and drones, draw your own maps, and train and compare
bots. The engine is the product; the app is an optional layer.

- [SYNOPSIS.md](SYNOPSIS.md): what the project is and why it exists.
- [ROADMAP.md](ROADMAP.md): phases and exit criteria. [docs/PROGRESS.md](docs/PROGRESS.md): dated log.

## The headline experiment

Question: does training with domain randomization (Model B) make a driving agent more robust than training with
fixed parameters (Model A)? Both are PPO agents with the same 5,000,000-step budget, 5 training seeds each, tested
in four worlds: D (nominal), R (the training range), E (wider than training) and HRP (a held-out "reality proxy"
with wind and motor vibration that the training ranges do not contain). The definitions and the test were fixed
before the evaluation ([docs/evaluation.md](docs/evaluation.md)).

**Verdict: the hypothesis was not supported.** Success in HRP was 77.0% for Model A and 67.9% for Model B
(exact one-sided permutation p = 0.9524, difference -9.0 points, 95% interval -17.6 to +0.9, Cliff's delta -0.60).
Success criterion 3 (B better than A on HRP) is **not met**. B degraded less as settings got harder: at the most
extreme setting the two are equal (65.3% against 65.7% in world E). Results are reported as they came out; nothing
was tuned after seeing them. Full tables: [docs/report.md](docs/report.md).

## The desktop app

`python -m synthax.app` opens a window with a home screen:

- **Car bot**: a junction with traffic (levels 0 to 3), a scripted driver or a model, four cameras, a plain-words
  status line, and Advanced panels for models, batch evaluation and A/B comparison.
- **Drone bot**: a quadrotor in three scenes (easy field, dense field, tunnel) flown by a scripted autopilot,
  random commands or a trained drone model (once one has been trained), in pseudo-3D with a flight readout;
  Keep trying (on for every pilot) starts the next flight on the next seed after each one ends.
- **Train a drone**: on the Drone screen, trains the drone learner from nothing in phases (Quick try, Proper or
  Long) with the phase ladder, the success in the current phase, attempts, time left and Stop, and shows the learner
  in the 3D view while it trains: attempt after attempt with their trails, a banner at each new phase, three speeds
  and buttons for its untrained, phase and newest models. The 3D drone is a sample: it flies a saved copy of the
  current policy, with the trial-and-error noise it practises with, while the real training attempts run headless in
  the background (the counter shows their number). When a run ends its model is listed under Who flies?. The
  command line is an advanced option ([docs/DRONE_TRAINING.md](docs/DRONE_TRAINING.md)).
- **Custom**: a map editor (obstacles, start, goal, up to 4 extra bots), saved maps, and "Test it" with a path
  follower, a model or random.
- **Train a bot**: trains a goal-only driver on a map or the junction (Quick try, Proper or Long) with a live
  learning curve.
- **Learning journey**: replays the milestones of a training run side by side and grades the final bot.

Details: [docs/app.md](docs/app.md).

## Screenshots

Taken from the running app at 1360 x 820.

![The home screen: three tiles for the car bot, the drone bot and the custom map editor](docs/img/home.png)

*Home: Car bot, Drone bot and Custom.*

![The car waiting at the line of a busy junction, seen from the chase camera, with cross traffic marked](docs/img/car_junction.png)

*Car bot: the expert driver yielding to cross traffic on the busy junction, chase camera.*

![The map editor with the Obstacle course example: boxes, a wall, cones, the start and the goal](docs/img/custom_editor.png)

*Custom: the map editor with the Obstacle course example.*

![The training readout: a learning curve rising to 78% with three stage markers](docs/img/training.png)

*Training: a Quick try on the junction, stopped after about 4 minutes of its 10; the curve is the share of the last 100 tries that reached the goal.*

![The learning journey: four saved moments of a training run, from untrained to stage d](docs/img/journey.png)

*Learning journey: the saved moments of that run, ready to replay side by side.*

![The drone in the bending tunnel on seed 60019, chase camera, flown by the autopilot](docs/img/drone_tunnel.png)

*Drone bot: the autopilot slowing for a gap in the tunnel, seed 60019.*

## Quick start

On Windows, double-click `run.bat`. It finds a Python that has numpy, pybullet and gymnasium and starts the app.
If none is found it offers to install them into `.mamba/` inside this folder (about 265 MB, needs internet).

```bash
pip install -e .            # see Setup below for the conda route on Windows (PyBullet needs it)
pip install pywebview       # optional: a native window; without it Edge or Chrome opens in app mode
python -m synthax.app       # options: --no-window, --port N, --fullscreen
```

A desktop shortcut can be made by pointing a shortcut at the Python of that environment with the arguments
`-m synthax.app` and the repository as the start folder.

## Results

| Experiment | Result | Limits |
| --- | --- | --- |
| Model A (fixed) on HRP | 77.0% | 5 training seeds; seed 0 was the tuned configuration |
| Model B (randomized) on HRP | 67.9% (p = 0.9524, criterion 3 not met) | same budget; HRP is a mild world |
| Goal-only learner, Narrow gap map | 100% (Wilson 0.98 to 1.00) | one map, one training seed, 200 seeds 60000 to 60199 |
| Scripted path follower, same map and seeds | 77.5% | |
| Random, do-nothing, same map | 0%, 0% | |
| Goal-only learner, junction with traffic | 52.5% (0.46 to 0.59); 6.5% collisions, 41% timeouts | one training seed, 200 seeds 60000 to 60199 |
| Scripted junction oracle, same seeds | 100% | uses privileged state |
| Drone autopilot, three scenes | 100 of 100 on each | scripted, seeds 60000 to 60099 |
| Drone, random commands | crashes 100 of 100 | |
| Learned drone: trained in phases | not trained yet; train it from the Drone screen (Train a drone); plan in [docs/DRONE_TRAINING.md](docs/DRONE_TRAINING.md) | see Limitations |

The learned drone starts knowing nothing and sees only its range rays, the goal's direction and distance and its
own motion, never the autopilot's path. It is trained with PPO in phases (empty arena with a close goal, the full
distance, random goal heights, then a third, two thirds and all of the easy field, the dense field, the tunnel)
and moves on only after passing the phase before. Only a 3-minute smoke run has been done so far: it passed the
three empty-arena phases and reached the first obstacle phase. The full training is a few hours on this laptop
(Train a drone, Long, on the Drone screen) and has not been run; it may well stop short of the dense field or the tunnel, and that would be reported as it
is.

The goal-only learner sees no route: only its lidar, the goal direction and its own motion, and it outputs steer
and throttle. It was trained on one map with small jitter, so the Narrow gap figure is a one-map result, not a
general driver.

## Reproduce the experiment

Needs torch and Stable-Baselines3 (`pip install -e ".[train]"`). Check out tag `phase5-results` to get the code
that produced the numbers. Training takes about 50 minutes per model on a laptop CPU.

```bash
python scripts/run_phase5_training.py > runs/phase5_training.log 2>&1
python scripts/evaluate_worlds.py --model runs/<name>/best_model.zip --vecnormalize runs/<name>/best_vecnormalize.pkl --workers 6
python scripts/phase5_report.py
```

Run the evaluation once per model (model_a_v4, model_a_s1 to s4, model_b_s0 to s4). More in "Phase 5" below. The
goal-only and drone numbers: `scripts/evaluate_goal.py` and `scripts/evaluate_drone.py` (commands in
[docs/CONTEXT.md](docs/CONTEXT.md), "How to run"). Check everything: `python scripts/final_check.py`.

## Architecture

- `src/synthax/engine`, `env`, `randomization`, `actuators`, `sensors`, `oracle`, `eval`: the Phase 1 to 5 engine,
  environment `Synthax-v0`, domain randomization and the evaluation statistics.
- `src/synthax/scene`: scenes as data ([docs/scene_format.md](docs/scene_format.md)); `sim`: the scene simulator,
  car, junction and goal-only environments ([docs/scene_platform.md](docs/scene_platform.md),
  [docs/junction.md](docs/junction.md)).
- `src/synthax/drone`: quadrotor world, scenes, autopilot, `Synthax-Drone-v0`, and the staged scenes of the drone
  learner (`scripts/train_drone.py`).
- `src/synthax/models`, `train`: numpy-only model runtime and the training curriculum.
- `src/synthax/server`: local-only HTTP server, sessions, evaluation jobs and the Canvas 2D browser client.
- A file-by-file map is in [docs/CONTEXT.md](docs/CONTEXT.md).

## Limitations

- The goal-only learner was trained on one map (and one junction), with a single training seed each; it does not
  generalise across maps.
- HRP was a mild test world: both groups scored about as well in HRP as in D, so it tests robustness weakly.
- The drone autopilot is scripted. The drone learner has had only short smoke runs; its full training (from the
  app, or the commands in [docs/DRONE_TRAINING.md](docs/DRONE_TRAINING.md)) has not been run.
- The car is a 2D physics model (bicycle-style steering and tyre forces on a plane), not a full vehicle simulator.
- Model A seed 0 was the tuned configuration, which favours Model A slightly.

## Project status

Phases 1 to 8 are done (engine, domain randomization, Model A, the Model A against Model B comparison, scene
platform and junction, live app, goal-only learner, drone). The drone learner is built and smoke-tested. Not
done: its full training, a learner that generalises
across maps, multi-learner training, and the junction Stage 7C model. See [ROADMAP.md](ROADMAP.md).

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
