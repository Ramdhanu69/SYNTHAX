# SYNTHAX

A headless 3D physics engine for testing how well Reinforcement Learning agents
handle conditions they were not trained on. It is a Python library. It runs on a
laptop CPU with no GPU.

- [SYNOPSIS.md](SYNOPSIS.md): what the project is and why it exists.
- [ROADMAP.md](ROADMAP.md): phases, exit criteria and repository layout.

## Status

Phase 1 (engine core) in progress: headless PyBullet world, seeded level
generation, planar robot control, raycast sensing, and tests.

## Setup

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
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
