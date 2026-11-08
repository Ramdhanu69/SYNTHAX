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
