"""Train the nine missing Phase 5 models one after another: Model A seeds 1 to 4, then Model B seeds 0 to 4.

    python scripts/run_phase5_training.py

Every run uses model_a_v4's configuration (5,000,000 steps, 8 environments, reward-only
VecNormalize, learning rate decaying linearly to 0, validation on all 100 levels every
250,000 steps); Model B adds --randomization on. A run whose model.zip exists is skipped and
a run interrupted after its first checkpoint is resumed, so the script can be restarted.
Each run writes its own runs/<name>/train.log. Exits with status 1 if any run failed.
"""

from __future__ import annotations

import argparse
import datetime
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
RUNS = [(f"model_a_s{s}", s, "off") for s in range(1, 5)] + [(f"model_b_s{s}", s, "on") for s in range(5)]
TOTAL_TIMESTEPS = 5_000_000


def plan(runs_dir: Path) -> list[tuple[str, int, str, str]]:
    """(name, seed, randomization, action) per run; action is skip, train, resume or stale (folder without checkpoint)."""
    out = []
    for name, seed, randomization in RUNS:
        run = runs_dir / name
        if (run / "model.zip").exists():
            action = "skip"
        elif not run.exists():
            action = "train"
        elif any((run / "checkpoints").glob("model_*_steps.zip")):
            action = "resume"
        else:
            action = "stale"
        out.append((name, seed, randomization, action))
    return out


def command(name: str, seed: int, randomization: str, resume: bool, runs_dir: Path) -> list[str]:
    cmd = [
        sys.executable, str(SCRIPTS / "train.py"), "--run-name", name, "--runs-dir", str(runs_dir),
        "--total-timesteps", str(TOTAL_TIMESTEPS), "--seed", str(seed), "--n-envs", "8", "--vec-normalize",
        "--lr-schedule", "linear", "--eval-episodes", "100", "--eval-freq", "250000",
        "--randomization", randomization,
    ]
    return cmd + ["--resume"] if resume else cmd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", default="runs")
    args = parser.parse_args(argv)
    runs_dir = Path(args.runs_dir)

    runs = plan(runs_dir)
    stale = [name for name, *_, action in runs if action == "stale"]
    if stale:
        print(f"folders without model.zip or checkpoint: {stale}; remove them and restart", flush=True)
        return 1
    failed = []
    for name, seed, randomization, action in runs:
        if action == "skip":
            print(f"{name}: model.zip exists, skipped", flush=True)
            continue
        now = datetime.datetime.now().isoformat(timespec="seconds")
        print(f"{now} {name}: {action} (seed {seed}, randomization {randomization})", flush=True)
        start = time.perf_counter()
        code = subprocess.run(command(name, seed, randomization, action == "resume", runs_dir)).returncode
        print(f"{name}: exit status {code} after {time.perf_counter() - start:.0f} s", flush=True)
        if code != 0:
            failed.append(name)
    print(f"failed runs: {failed or 'none'}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
