"""Evaluate a goal-only model (.npz, Synthax-Goal-v0) and the baselines on the same seeded episodes.

    python scripts/evaluate_goal.py --map custom_maps/narrow-gap.json --model models/goal_gap.npz
    python scripts/evaluate_goal.py --junction --model models/goal_junction.npz --episodes 200
    python scripts/evaluate_goal.py --map custom_maps/narrow-gap.json          (baselines only)

Policies: the model (when given), random (uniform actions seeded by the episode seed),
zero (do nothing) and the expert: the path follower on the map's route when the document
has one, the JunctionOracle on the junction. Experts read privileged state (the route);
the model sees only the goal-only observation. Episode i uses level seed and environment
seed start_seed + i, the map with jitter on (the last curriculum stage), and on the
junction traffic levels 0 to 3 cycled by level seed. Prints and saves (--out, JSON) the
success, collision and timeout rates with Wilson 95% intervals and the mean steps.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from synthax.env import EnvConfig
from synthax.eval.stats import wilson
from synthax.models.builtin import RandomModel, ZeroModel
from synthax.models.numpy_mlp import load_mlp
from synthax.sim.goal_env import CustomSource, GoalEnv, JunctionGoalSource
from synthax.sim.junction_oracle import JunctionOracle
from synthax.sim.path_follower import EgoPathFollower

JITTER = 0.1  # m and rad, as scripts/train_goal.py trains the last stage
OUTCOMES = ("success", "collision", "timeout")


def make_env(document: dict | None, jitter: float) -> GoalEnv:
    if document is None:
        return GoalEnv(JunctionGoalSource(), EnvConfig(), tracks=True)
    return GoalEnv(CustomSource(document, jitter), EnvConfig(), tracks=bool(document.get("bots")))


def run_episodes(env: GoalEnv, policy: Callable[[GoalEnv, int], Callable[[np.ndarray], np.ndarray]],
                 seeds: range) -> list[dict[str, Any]]:
    """One episode per seed; ``policy(env, seed)`` is called after each reset and returns ``act(obs)``."""
    rows = []
    for seed in seeds:
        obs, info = env.reset(seed=seed, options={"level_seed": seed})
        act = policy(env, seed)
        total, done = 0.0, False
        while not done:
            obs, reward, terminated, truncated, info = env.step(act(obs))
            total += reward
            done = terminated or truncated
        outcome = "success" if info["success"] else "collision" if info["collided"] else "timeout"
        rows.append({"seed": seed, "outcome": outcome, "steps": info["episode_steps"], "return": total,
                     "collided_with": info["collided_with"], "traffic_level": env.scene.metadata.get("traffic_level")})
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    out: dict[str, Any] = {"episodes": n}
    for k in OUTCOMES:
        count = sum(r["outcome"] == k for r in rows)
        out[k] = {"count": count, "rate": count / n, "wilson95": list(wilson(count, n))}
    out["mean_steps"] = sum(r["steps"] for r in rows) / n
    out["mean_return"] = sum(r["return"] for r in rows) / n
    return out


def policies(model_path: str | None, document: dict | None, obs_dim: int) -> dict[str, Callable]:
    """name -> policy(env, seed) -> act(obs); the expert only where one exists."""
    out: dict[str, Callable] = {}
    if model_path:
        model = load_mlp(model_path)
        if model.manifest["obs_dim"] != obs_dim:
            raise SystemExit(f"{model_path}: the model takes {model.manifest['obs_dim']} observation values; "
                             f"this map gives {obs_dim}")
        out["model"] = lambda env, seed: model.act
    out["random"] = lambda env, seed: RandomModel(env, seed).act
    out["zero"] = lambda env, seed: ZeroModel(env, seed).act
    if document is None:
        out["expert"] = lambda env, seed: JunctionOracle(env)
    elif document.get("route"):
        out["expert"] = lambda env, seed: EgoPathFollower(env)
    return out


def main(argv: list[str] | None = None) -> dict[str, Any]:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("--map", help="a custom map document (JSON)")
    where.add_argument("--junction", action="store_true")
    p.add_argument("--model", help="a goal-only model (.npz); without it only the baselines run")
    p.add_argument("--episodes", type=int, default=100)
    p.add_argument("--start-seed", type=int, default=50000, help="validation seeds (docs/seeds_scenes.md)")
    p.add_argument("--jitter", type=float, default=JITTER, help="custom maps only")
    p.add_argument("--out", help="JSON path (default runs/goal_eval/<model stem or 'baselines'>_<map>.json)")
    args = p.parse_args(argv)

    document = None if args.junction else json.loads(Path(args.map).read_text(encoding="utf-8"))
    env = make_env(document, args.jitter)
    seeds = range(args.start_seed, args.start_seed + args.episodes)
    table = policies(args.model, document, env.observation_space.shape[0])
    results, episodes = {}, {}
    start = time.perf_counter()
    for name, policy in table.items():
        episodes[name] = run_episodes(env, policy, seeds)
        results[name] = summarize(episodes[name])
    env.close()
    seconds = time.perf_counter() - start

    where = "junction" if args.junction else Path(args.map).stem
    data = {
        "map": "junction" if args.junction else args.map,
        "map_hash": None if args.junction else env.source.map_hash,
        "model": args.model,
        "jitter": None if args.junction else args.jitter,
        "seeds": [seeds[0], seeds[-1]],
        "expert": None if "expert" not in table else ("junction oracle" if args.junction else "path follower"),
        "seconds": seconds,
        "results": results,
        "episodes": episodes,
    }
    out = Path(args.out or Path("runs") / "goal_eval" / f"{Path(args.model).stem if args.model else 'baselines'}_{where}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")

    print(f"{where}: {args.episodes} episodes per policy, seeds {seeds[0]} to {seeds[-1]}, {seconds:.1f} s -> {out}")
    if "expert" not in table:
        print("  expert: none (the map has no route)")
    print(f"  {'policy':8} {'success (Wilson 95%)':28} {'collision':28} {'timeout':28} mean steps")
    for name, r in results.items():
        cells = [f"{r[k]['rate']:6.1%} ({r[k]['wilson95'][0]:.2f} to {r[k]['wilson95'][1]:.2f})" for k in OUTCOMES]
        print(f"  {name:8} " + " ".join(f"{c:28}" for c in cells) + f" {r['mean_steps']:.0f}")
    return data


if __name__ == "__main__":
    main()
