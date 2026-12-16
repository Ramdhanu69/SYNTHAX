"""Train the goal-only drone (Synthax-Drone-v0) with PPO and the staged drone curriculum.

    python scripts/train_drone.py --out runs/drone_s0 --total-timesteps 4000000 --max-hours 1.5
    python scripts/train_drone.py --out runs/drone_s0 --resume --total-timesteps 12000000 --max-hours 4
    python scripts/train_drone.py --out runs/drone_tunnel --start-stage f --init-from runs/drone_s0/best_model.zip \
        --total-timesteps 4000000

The structure of train_goal.py: PPO with the Phase 5 settings (TrainConfig defaults, linear
learning-rate decay, reward-only VecNormalize), the curriculum (synthax.train.curriculum, kind
drone) from stage a or --start-stage, scenes from synthax.drone.stages.DroneGoalSource. Each
finished episode of the current stage counts toward promotion; new stages reach the workers
before their next reset. Writes RUN_DIR/:

- config.json, train.log, curriculum.json (the curriculum state at the end);
- progress.jsonl: one JSON line every PROGRESS_EVERY steps and at the end (step, wall_seconds,
  stage, stage_success, episodes, then success, collision, timeout rates and mean_return over
  the last RECENT episodes);
- checkpoints/: model_<n>_steps.zip, model_vecnormalize_<n>_steps.pkl and curriculum_<n>_steps.json
  every --checkpoint-freq steps and at the end;
- best_model.zip, best_vecnormalize.pkl, best.json: the model at the furthest stage with the
  highest rolling stage success, checked at each progress line;
- model.zip, vecnormalize.pkl: the final model;
- latest.npz: the checkpoint's policy as a weights-only model, rewritten at every checkpoint;
- milestones/NN_label.npz and milestones.json: weights-only models at the start (untrained), at
  every promotion (stage_<new stage>) and at the end (final).

The run ends at --total-timesteps, after --max-hours of wall time in this invocation, or when a
file named STOP appears in RUN_DIR (the file is removed); each way it saves, checkpoints and
exports. At the end the best model is exported to models/<run>.npz (--models-dir) with its .json
recording the env id, observation size, seed, steps and the stage reached. --resume continues
from the newest checkpoint with the run's saved settings; pass the new --total-timesteps.
--init-from starts a new run from the weights of another run's model zip (the learning rate
schedule and step count start fresh).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import re
import sys
import time
from collections import deque
from dataclasses import asdict
from functools import partial
from pathlib import Path

import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.utils import LinearSchedule
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecNormalize

from evaluate_policy import machine, versions
from synthax.drone.env import DroneEnv
from synthax.drone.stages import DroneGoalSource
from synthax.models.adapter import now_iso
from synthax.models.numpy_mlp import NumpyMLP
from synthax.models.sb3_export import export_ppo
from synthax.train.curriculum import STAGES, Curriculum
from train import Tee, TrainConfig, git_commit, latest_checkpoint

ENV_ID = "Synthax-Drone-v0"
N_ENVS = 4  # scripts/benchmark_drone.py: 4 workers give about 1,900 env steps/s; 5 and 6 add almost nothing
PROGRESS_EVERY = 4096  # steps between progress lines
RECENT = 100  # episodes in the progress rates
STOP_CHECK = 16  # control steps of the vector env between looks for the STOP file and the clock
LATEST = "latest.npz"
LATEST_EVERY = 16_384  # steps between latest.npz refreshes, so a viewer watching the run sees it get better
MILESTONES = "milestones"  # folder; its index is milestones.json
STAGE_NAMES = [s["name"] for s in STAGES["drone"]]


def make_env(stage: dict) -> Monitor:
    torch.set_num_threads(1)
    return Monitor(DroneEnv(DroneGoalSource(stage)))


def make_vec_env(stage: dict, n_envs: int):
    fns = [partial(make_env, stage) for _ in range(n_envs)]
    if n_envs == 1:
        return DummyVecEnv(fns)
    try:
        vec = SubprocVecEnv(fns, start_method="spawn")
        vec.reset()
        return vec
    except (OSError, EOFError, RuntimeError) as err:
        print(f"SubprocVecEnv failed ({err!r}); falling back to DummyVecEnv in this process.", flush=True)
        return DummyVecEnv(fns)


def write_npz(mlp: NumpyMLP, path: Path) -> None:
    tmp = path.with_name(f".{path.stem}.tmp.npz")
    mlp.save(tmp)
    for _ in range(20):
        try:
            return os.replace(tmp, path)
        except PermissionError:  # Windows: a viewer has the old file open for the moment it reads it
            time.sleep(0.05)
    os.replace(tmp, path)


def export_npz(model_zip: Path, name: str, std: list[float] | None = None) -> NumpyMLP:
    # The run's VecNormalize normalises rewards only (norm_obs=False), so the policy needs no statistics.
    mlp = export_ppo(model_zip, None, name[:100], ENV_ID)
    if std is not None:  # a viewer of the run flies it with the learner's own exploration noise
        mlp.manifest["action_std"] = std
    return mlp


def add_milestone(run_dir: Path, model_zip: Path, label: str, step: int, stage: str, rate: float | None,
                  std: list[float] | None = None) -> dict:
    """Export ``model_zip`` as milestones/NN_label.npz and add it to milestones.json."""
    index = run_dir / "milestones.json"
    entries = json.loads(index.read_text()) if index.exists() else []
    if label == "final":
        for old in entries:
            if old["label"] == "final":
                (run_dir / MILESTONES / old["file"]).unlink(missing_ok=True)
        entries = [e for e in entries if e["label"] != "final"]
    n = max((e["index"] for e in entries), default=-1) + 1
    entry = {"index": n, "label": label, "file": f"{n:02d}_{label}.npz", "step": step, "stage": stage,
             "stage_success": rate}
    (run_dir / MILESTONES).mkdir(exist_ok=True)
    write_npz(export_npz(model_zip, f"drone {run_dir.name} {label}", std), run_dir / MILESTONES / entry["file"])
    tmp = index.with_name(".milestones.tmp.json")
    tmp.write_text(json.dumps(entries + [entry], indent=1))
    os.replace(tmp, index)
    return entry


class CurriculumProgress(BaseCallback):
    """Applies the curriculum, writes progress.jsonl, checkpoints, keeps the best model, honours STOP and the clock."""

    def __init__(self, curriculum: Curriculum, run_dir: Path, checkpoint_freq: int, wall_offset: float,
                 max_seconds: float | None) -> None:
        super().__init__()
        self.curriculum = curriculum
        self.run_dir = run_dir
        self.checkpoint_freq = checkpoint_freq
        self.wall_offset = wall_offset
        self.max_seconds = max_seconds
        self.recent: deque[tuple[str, float]] = deque(maxlen=RECENT)
        self.start = time.perf_counter()
        best = run_dir / "best.json"
        if best.exists():
            b = json.loads(best.read_text())
            self.best = (STAGE_NAMES.index(b["stage"]), -1.0 if b["stage_success"] is None else b["stage_success"])
        else:
            self.best = (-1, -1.0)

    def _on_training_start(self) -> None:
        n = self.num_timesteps
        self.next_progress = (n // PROGRESS_EVERY + 1) * PROGRESS_EVERY
        self.next_checkpoint = (n // self.checkpoint_freq + 1) * self.checkpoint_freq
        self.next_latest = (n // LATEST_EVERY + 1) * LATEST_EVERY
        if not (self.run_dir / "milestones.json").exists():
            self._milestone("untrained", self.curriculum.stage["name"], None)

    def _on_step(self) -> bool:
        c = self.curriculum
        for done, info in zip(self.locals["dones"], self.locals["infos"]):
            if not done:
                continue
            outcome = "success" if info["success"] else "collision" if info["collided"] else "timeout"
            self.recent.append((outcome, float(info["episode"]["r"])))
            if info["stage"] != c.stage["name"]:
                continue
            passed = c.stage["name"]
            window = (c.results + [bool(info["success"])])[-c.window :]
            if c.record(info["success"]):
                self.training_env.env_method("set_stage", c.stage)
                print(f"curriculum: stage {c.stage['name']} from step {self.num_timesteps} "
                      f"(episode {c.episodes})", flush=True)
                self._milestone(f"stage_{c.stage['name']}", passed, sum(window) / len(window))
        if self.num_timesteps >= self.next_progress:
            self.next_progress += PROGRESS_EVERY
            self._progress()
        if self.num_timesteps >= self.next_checkpoint:
            self.next_checkpoint += self.checkpoint_freq
            self._checkpoint()
        if self.num_timesteps >= self.next_latest:
            self.next_latest += LATEST_EVERY
            self._latest()
        if self.n_calls % STOP_CHECK == 0:
            stop = self.run_dir / "STOP"
            if stop.exists():
                stop.unlink()
                print(f"STOP file found: stopping at {self.num_timesteps} steps", flush=True)
                return False
            if self.max_seconds is not None and time.perf_counter() - self.start >= self.max_seconds:
                print(f"--max-hours reached: stopping at {self.num_timesteps} steps", flush=True)
                return False
        return True

    def _on_training_end(self) -> None:
        self._progress()
        last = self._checkpoint(finished=True)
        add_milestone(self.run_dir, last, "final", self.num_timesteps, self.curriculum.stage["name"],
                      self.curriculum.success_rate())

    def _std(self) -> list[float]:
        return self.model.policy.log_std.detach().exp().tolist()

    def _milestone(self, label: str, stage: str, rate: float | None) -> None:
        tmp = self.run_dir / ".milestone.zip"
        self.model.save(tmp)
        try:
            add_milestone(self.run_dir, tmp, label, self.num_timesteps, stage, rate, self._std())
        finally:
            tmp.unlink(missing_ok=True)

    def _latest(self) -> None:
        tmp = self.run_dir / ".latest.zip"
        self.model.save(tmp)
        try:
            write_npz(export_npz(tmp, f"drone {self.run_dir.name} latest", self._std()), self.run_dir / LATEST)
        finally:
            tmp.unlink(missing_ok=True)

    def _progress(self) -> None:
        c, recent = self.curriculum, self.recent
        rate = c.success_rate()
        line = {
            "step": self.num_timesteps,
            "wall_seconds": round(self.wall_offset + time.perf_counter() - self.start, 1),
            "stage": c.stage["name"],
            "stage_success": rate,
            "episodes": c.episodes,
            **{k: (sum(o == k for o, _ in recent) / len(recent) if recent else None)
               for k in ("success", "collision", "timeout")},
            "mean_return": sum(r for _, r in recent) / len(recent) if recent else None,
        }
        with open(self.run_dir / "progress.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
        key = (c.index, -1.0 if rate is None else rate)
        if key > self.best:
            self.best = key
            self.model.save(self.run_dir / "best_model")
            self.model.get_vec_normalize_env().save(str(self.run_dir / "best_vecnormalize.pkl"))
            best = {"step": self.num_timesteps, "stage": c.stage["name"], "stage_success": rate}
            (self.run_dir / "best.json").write_text(json.dumps(best))

    def _checkpoint(self, finished: bool = False) -> Path:
        n, d = self.num_timesteps, self.run_dir / "checkpoints"
        self.model.save(d / f"model_{n}_steps")
        self.model.get_vec_normalize_env().save(str(d / f"model_vecnormalize_{n}_steps.pkl"))
        self.curriculum.save(d / f"curriculum_{n}_steps.json")
        # A finished run's latest.npz is flown as it is; while it practises, with its exploration noise.
        std = None if finished else self._std()
        write_npz(export_npz(d / f"model_{n}_steps.zip", f"drone {self.run_dir.name} latest", std), self.run_dir / LATEST)
        return d / f"model_{n}_steps.zip"


def export_best(run_dir: Path, drone: dict, seed: int, models_dir: Path = Path("models")) -> Path:
    """Export best_model.zip to models/<run>.npz with its .json record; returns the .npz path."""
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", run_dir.name)[:64]
    best = json.loads((run_dir / "best.json").read_text())
    mlp = export_ppo(run_dir / "best_model.zip", run_dir / "best_vecnormalize.pkl", f"drone {run_dir.name}", ENV_ID)
    models_dir.mkdir(parents=True, exist_ok=True)
    out = models_dir / f"{stem}.npz"
    mlp.save(out)
    record = {
        "model": out.name, "env_id": ENV_ID, "obs_dim": mlp.manifest["obs_dim"], "seed": seed, "steps": best["step"],
        "stage": best["stage"], "stage_success": best["stage_success"], "start_stage": drone["start_stage"],
        "init_from": drone["init_from"], "run_dir": str(run_dir), "created": now_iso(),
    }
    out.with_suffix(".json").write_text(json.dumps(record, indent=2))
    return out


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    d = TrainConfig(run_name="")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True, help="the run folder")
    p.add_argument("--total-timesteps", type=int, default=d.total_timesteps)
    p.add_argument("--max-hours", type=float, help="end cleanly after this much wall time in this invocation")
    p.add_argument("--n-envs", type=int, default=N_ENVS)
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--start-stage", choices=STAGE_NAMES, default=STAGE_NAMES[0], help="the curriculum stage to begin at")
    p.add_argument("--init-from", type=Path, help="a model zip (another run's best_model.zip) to take the weights from")
    p.add_argument("--resume", action="store_true", help="continue from the newest checkpoint")
    p.add_argument("--checkpoint-freq", type=int, default=d.checkpoint_freq)
    p.add_argument("--models-dir", type=Path, default=Path("models"), help="where the best model is exported")
    args = p.parse_args(argv)
    if args.resume and (args.init_from or args.start_stage != STAGE_NAMES[0]):
        p.error("--resume takes the stage and weights from the run; not with --start-stage or --init-from")
    if args.max_hours is not None and args.max_hours <= 0:
        p.error("--max-hours must be positive")
    if args.init_from and not args.init_from.is_file():
        p.error(f"--init-from: no file {args.init_from}")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    run_dir = Path(args.out)
    if run_dir.exists() and not args.resume:
        sys.exit(f"{run_dir} already exists; choose another --out or pass --resume")
    ckpt_steps, ckpt = latest_checkpoint(run_dir) if args.resume else (0, None)
    if args.resume and ckpt is None:
        sys.exit(f"cannot resume: no checkpoint in {run_dir / 'checkpoints'}")
    if args.resume and ckpt_steps >= args.total_timesteps:
        sys.exit(f"{ckpt} is already at {ckpt_steps} steps; raise --total-timesteps to continue")
    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(sys.stdout, run_dir / "train.log")

    config_path = run_dir / "config.json"
    entry = {"start_time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "commit": git_commit()}
    if args.resume:  # settings come from the saved run; only the step budget and the clock can change
        saved = json.loads(config_path.read_text())
        cfg, drone = TrainConfig(**saved["train"]), saved["drone"]
        saved["resumes"] = saved.get("resumes", []) + [
            {**entry, "total_timesteps": args.total_timesteps, "max_hours": args.max_hours}]
        config_path.write_text(json.dumps(saved, indent=2))
        cfg.total_timesteps = args.total_timesteps
        curriculum = Curriculum.load(run_dir / "checkpoints" / f"curriculum_{ckpt_steps}_steps.json")
        lines = (run_dir / "progress.jsonl").read_text().splitlines()
        wall_offset = json.loads(lines[-1])["wall_seconds"] if lines else 0.0
    else:
        cfg = TrainConfig(run_name=run_dir.name, total_timesteps=args.total_timesteps, seed=args.seed,
                          n_envs=args.n_envs, lr_schedule="linear", vec_normalize=True,
                          checkpoint_freq=args.checkpoint_freq)
        curriculum = Curriculum("drone")
        curriculum.index = STAGE_NAMES.index(args.start_stage)
        drone = {"start_stage": args.start_stage, "init_from": str(args.init_from) if args.init_from else None,
                 "curriculum": {"window": curriculum.window, "threshold": curriculum.threshold}}
        wall_offset = 0.0
        config_path.write_text(json.dumps({
            "train": asdict(cfg),
            "drone": drone,
            "env_id": ENV_ID,
            "max_hours": args.max_hours,
            "seeds": {
                "training": cfg.seed,
                "vector_env_i": f"{cfg.seed} + i for i in 0..{cfg.n_envs - 1}",
                "torch_and_numpy": cfg.seed,
                "training_levels": "drawn per episode by each environment from its own generator (0 to 2^31 - 2)",
            },
            "versions": versions(),
            "machine": machine(),
            "platform": platform.platform(),
            **entry,
        }, indent=2))
    torch.set_num_threads(cfg.torch_threads)

    vec = make_vec_env(curriculum.stage, cfg.n_envs)
    stats = run_dir / "checkpoints" / f"model_vecnormalize_{ckpt_steps}_steps.pkl"
    vec = (VecNormalize.load(str(stats), vec) if ckpt
           else VecNormalize(vec, norm_obs=False, norm_reward=True, gamma=cfg.gamma))
    if ckpt:
        model = PPO.load(ckpt, env=vec, device="cpu")
        model.set_random_seed(cfg.seed + model.num_timesteps)  # the saved RNG state is not restored
        print(f"resuming from {ckpt} at {model.num_timesteps} steps, stage {curriculum.stage['name']}", flush=True)
    else:
        model = PPO(
            "MlpPolicy", vec, learning_rate=LinearSchedule(cfg.learning_rate, 0.0, 1.0), n_steps=cfg.n_steps,
            batch_size=cfg.batch_size, n_epochs=cfg.n_epochs, gamma=cfg.gamma, gae_lambda=cfg.gae_lambda,
            clip_range=cfg.clip_range, ent_coef=cfg.ent_coef, policy_kwargs={"net_arch": cfg.net_arch},
            seed=cfg.seed, device="cpu", verbose=0,
        )
        if args.init_from:
            model.set_parameters(str(args.init_from), exact_match=True, device="cpu")
            print(f"weights from {args.init_from}; starting at stage {curriculum.stage['name']}", flush=True)
    max_seconds = None if args.max_hours is None else args.max_hours * 3600.0
    model.learn(
        total_timesteps=cfg.total_timesteps - model.num_timesteps,
        callback=CurriculumProgress(curriculum, run_dir, cfg.checkpoint_freq, wall_offset, max_seconds),
        reset_num_timesteps=not ckpt,
    )
    model.save(run_dir / "model")
    vec.save(str(run_dir / "vecnormalize.pkl"))
    vec.close()
    curriculum.save(run_dir / "curriculum.json")
    out = export_best(run_dir, drone, cfg.seed, args.models_dir)
    print(f"done: {model.num_timesteps} steps, stage {curriculum.stage['name']}; best model exported to {out}",
          flush=True)


if __name__ == "__main__":
    main()
