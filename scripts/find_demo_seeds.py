"""Find junction episodes worth showing and write the demo playlist.

    python scripts/find_demo_seeds.py --first 40000 --count 40 --levels 1,2,3

Runs ``JunctionOracle`` on ``JunctionEnv`` exactly as a live session does (environment seed =
level seed) and sorts each episode into one category: ``collision`` (touched anything),
``close_call`` (succeeded with the smallest clearance to a bot under ``CLOSE_CALL`` m),
``long_wait`` (waited at the stop line ``LONG_WAIT`` s or more) or ``clean`` (any other
success). Timeouts are left out. Keeps the first ``--per-category`` of each, in seed order,
and writes them validated to ``scenes/demo/demo_playlist.json`` (``synthax.server.demo``).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from synthax.server.demo import CATEGORIES, FORMAT, PLAYLIST_PATH, VERSION, validate_playlist
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.junction_oracle import JunctionOracle

CLOSE_CALL = 0.3  # m
LONG_WAIT = 5.0  # s
MOVES = {"straight": "goes straight on", "left": "turns left", "right": "turns right"}
TITLES = {"clean": "Clean crossing", "close_call": "Close call", "collision": "Collision", "long_wait": "Long wait"}


def run_episode(env: JunctionEnv, oracle: JunctionOracle, seed: int) -> dict:
    obs, info = env.reset(seed=seed, options={"level_seed": seed})
    waited, done = 0, False
    while not done:
        obs, _, terminated, truncated, info = env.step(oracle(obs))
        waited += oracle.phase == "wait"
        done = terminated or truncated
    dt = 1.0 / env.config.control_hz
    return {
        "seed": seed,
        "intent": env.scene.metadata["intent"],
        "success": bool(info["success"]),
        "collided_with": info["collided_with"],
        "seconds": info["episode_steps"] * dt,
        "waited": waited * dt,
        "min_clearance": float(info["min_clearance"]),
    }


def classify(ep: dict) -> str | None:
    if ep["collided_with"] is not None:
        return "collision"
    if not ep["success"]:
        return None
    if ep["min_clearance"] < CLOSE_CALL:
        return "close_call"
    if ep["waited"] >= LONG_WAIT:
        return "long_wait"
    return "clean"


def caption(category: str, ep: dict) -> str:
    move, t = MOVES[ep["intent"]], ep["seconds"]
    if category == "collision":
        return f"The car {move} and touches {ep['collided_with']} after {t:.1f} s."
    if category == "close_call":
        return f"The car {move}; the nearest bot passes {ep['min_clearance']:.2f} m away. Arrives in {t:.1f} s."
    if category == "long_wait":
        return f"The car waits {ep['waited']:.1f} s at the line for a gap in cross traffic, then {move}."
    return f"The car {move} with no conflict and arrives in {t:.1f} s."


def find(first: int, count: int, levels: list[int], per_category: int) -> dict:
    found: dict[str, list[dict]] = {c: [] for c in CATEGORIES}
    for level in levels:
        env = JunctionEnv(level)
        oracle = JunctionOracle(env)
        try:
            for seed in range(first, first + count):
                ep = run_episode(env, oracle, seed)
                category = classify(ep)
                if category is None or len(found[category]) >= per_category:
                    continue
                found[category].append(
                    {
                        "scene": "junction",
                        "seed": seed,
                        "traffic_level": level,
                        "category": category,
                        "title": f"{TITLES[category]}: traffic level {level}, seed {seed}",
                        "caption": caption(category, ep),
                    }
                )
        finally:
            env.close()
    entries = [e for c in ("clean", "long_wait", "close_call", "collision") for e in found[c]]
    return validate_playlist({"format": FORMAT, "version": VERSION, "entries": entries})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--first", type=int, default=40000, help="first level seed")
    parser.add_argument("--count", type=int, default=40, help="level seeds per traffic level")
    parser.add_argument("--levels", default="1,2,3", help="traffic levels, comma separated")
    parser.add_argument("--per-category", type=int, default=3, help="episodes kept per category")
    parser.add_argument("--out", default=f"scenes/{PLAYLIST_PATH}")
    args = parser.parse_args(argv)
    levels = [int(x) for x in args.levels.split(",")]
    if args.first < 0 or args.count < 1 or args.per_category < 1 or any(not 0 <= lv <= 3 for lv in levels):
        parser.error("seeds must be non-negative, counts at least 1 and levels 0 to 3")
    playlist = find(args.first, args.count, levels, args.per_category)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(playlist, indent=2) + "\n", encoding="utf-8")
    counts = {c: sum(e["category"] == c for e in playlist["entries"]) for c in CATEGORIES}
    print(f"wrote {out}: " + ", ".join(f"{n} {c}" for c, n in counts.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
