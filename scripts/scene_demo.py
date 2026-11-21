"""Drive ``scenes/two_rooms.json`` with the scene oracle while two scripted actors cross its path.

Prints a short text trace and writes the replay trace as JSON. Run from the repository root:

    python scripts/scene_demo.py --out runs/scene_demo_trace.json
"""

from __future__ import annotations

import argparse
import math
from dataclasses import replace
from pathlib import Path

from synthax.scene import ActorSpec, Behavior, Scene, VehicleSpec, load_scene, validate_scene
from synthax.sim import SceneEnv
from synthax.sim.oracle import SceneOracle
from synthax.sim.trace import TraceRecorder

ROOT = Path(__file__).resolve().parents[1]
PRINT_EVERY = 15  # control steps


def demo_scene() -> Scene:
    """``two_rooms`` plus two actors that cross the ego's straight line y = 0."""
    vehicle = VehicleSpec("diffdrive")
    actors = (
        ActorSpec(
            "crosser_left",
            vehicle,
            (-1.0, -3.2, math.pi / 2.0),
            Behavior("waypoints", speed=0.5, points=((-1.0, 3.2),), on_finish="despawn"),
        ),
        ActorSpec("crosser_right", vehicle, (2.0, 3.2, -math.pi / 2.0), Behavior("constant_velocity", speed=0.4)),
    )
    scene = replace(load_scene(ROOT / "scenes" / "two_rooms.json"), actors=actors)
    validate_scene(scene)
    return scene


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "runs" / "scene_demo_trace.json")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    scene = demo_scene()
    env = SceneEnv(scene)
    oracle = SceneOracle(env)
    recorder = TraceRecorder(scene.name, 1.0 / env.config.control_hz)
    obs, info = env.reset(seed=args.seed)
    recorder.record(env.world.snapshot(), info)
    while True:
        obs, _, terminated, truncated, info = env.step(oracle(obs))
        recorder.record(env.world.snapshot(), info)
        frame = recorder.frames[-1]
        if frame["step"] % PRINT_EVERY == 0 or frame["events"] or terminated or truncated:
            poses = "  ".join(
                f"{vid} ({x:+.2f}, {y:+.2f})" if vid not in env.world.despawned else f"{vid} (despawned)"
                for vid, (x, y, _) in frame["poses"].items()
            )
            events = "".join(f"  [{e}]" for e in frame["events"])
            print(f"t={frame['step'] * recorder.dt:5.2f}s  {poses}{events}")
        if terminated or truncated:
            break
    env.close()

    outcome = "goal" if info["success"] else f"collision with {info['collided_with']}" if info["collided"] else "time out"
    print(f"outcome: {outcome} after {info['episode_steps']} steps; actor collisions: {info['actor_collisions']}")
    recorder.save(args.out)
    print(f"trace: {args.out} ({len(recorder.frames)} frames)")


if __name__ == "__main__":
    main()
