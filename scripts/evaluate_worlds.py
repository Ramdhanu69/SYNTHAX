"""Evaluate one trained model in the Phase 5 worlds D, R, E, HRP and on the extrapolation curve.

    python scripts/evaluate_worlds.py --model runs/model_a_v4/best_model.zip \
        --vecnormalize runs/model_a_v4/best_vecnormalize.pkl

Writes runs/<name>/worlds.json (name defaults to the model's folder) with one record per
episode: world, level seed, parameter seed (= environment seed = level seed), outcome, steps
and return. The worlds use levels 30000 to 30999; the extra curve points (k = 0.5, 1.5, 2, 2.5)
use 30000 to 30499. Deterministic policy, one episode per level.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from dataclasses import asdict
from pathlib import Path

import gymnasium as gym
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

import synthax  # noqa: F401  (registers Synthax-v0)
from evaluate_policy import machine, run_episodes, versions
from synthax.eval import HRP_EFFECTS, settings, world_config

_model = None
_norm = None
_envs: dict[str, gym.Env] = {}


def _init(model_path: str, norm_path: str | None) -> None:
    global _model, _norm
    torch.set_num_threads(1)
    _model = PPO.load(model_path, device="cpu")
    if norm_path:
        _norm = VecNormalize.load(norm_path, DummyVecEnv([lambda: gym.make("Synthax-v0")]))
        _norm.training = False


def _run(task: tuple[str, list[int]]) -> list[dict]:
    setting, seeds = task
    if setting not in _envs:
        _envs[setting] = gym.make("Synthax-v0", config=world_config(setting))
    return [
        {"world": setting, "level_seed": r["seed"], "param_seed": r["seed"], "outcome": r["outcome"],
         "steps": r["steps"], "return": r["return"]}
        for r in run_episodes(_model, _envs[setting], seeds, _norm)
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="path to a PPO .zip file")
    parser.add_argument("--vecnormalize", help="VecNormalize statistics saved with the model (.pkl)")
    parser.add_argument("--name", help="model name (default: the model's folder name)")
    parser.add_argument("--out", help="output path (default: runs/<name>/worlds.json)")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--start-seed", type=int, default=30000)
    parser.add_argument("--levels", type=int, default=1000, help="levels per world")
    parser.add_argument("--curve-levels", type=int, default=500, help="levels per extra curve point")
    parser.add_argument("--chunk", type=int, default=25, help="levels per worker task")
    args = parser.parse_args(argv)

    name = args.name or Path(args.model).parent.name
    out = Path(args.out or Path("runs") / name / "worlds.json")
    levels = range(args.start_seed, args.start_seed + args.levels)
    curve_levels = range(args.start_seed, args.start_seed + args.curve_levels)
    plan = settings(levels, curve_levels)
    tasks = [(s, list(r[i : i + args.chunk])) for s, r in plan for i in range(0, len(r), args.chunk)]

    start = time.perf_counter()
    with mp.get_context("spawn").Pool(args.workers, _init, (args.model, args.vecnormalize)) as pool:
        episodes = [e for batch in pool.imap_unordered(_run, tasks) for e in batch]
    seconds = time.perf_counter() - start
    order = {s: i for i, (s, _) in enumerate(plan)}
    episodes.sort(key=lambda e: (order[e["world"]], e["level_seed"]))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "name": name,
        "model": args.model,
        "vecnormalize": args.vecnormalize,
        "levels": [levels.start, levels.stop - 1],
        "curve_levels": [curve_levels.start, curve_levels.stop - 1],
        "hrp_effects": asdict(HRP_EFFECTS),
        "workers": args.workers,
        "seconds": seconds,
        "machine": machine(),
        "versions": versions(),
        "episodes": episodes,
    }, indent=1), encoding="utf-8")

    print(f"{name}: {len(episodes)} episodes in {seconds:.1f} s with {args.workers} workers -> {out}")
    for setting, _ in plan:
        sel = [e for e in episodes if e["world"] == setting]
        ok = sum(e["outcome"] == "success" for e in sel)
        print(f"  {setting:6} {ok} / {len(sel)} = {ok / len(sel):.1%}")


if __name__ == "__main__":
    main()
