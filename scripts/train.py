"""Train a PPO agent on Synthax-v0 (Model A: randomization off, nominal parameters).

    python scripts/train.py --run-name model_a --total-timesteps 2000000 --seed 0

Writes runs/<run-name>/: config.json, tb/, checkpoints/, best_model.zip (chosen on the
validation levels), model.zip (final), validation.csv and train.log. Add --resume to
continue from the newest checkpoint of an existing run.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import platform
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

import gymnasium as gym
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback, CallbackList, CheckpointCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.utils import LinearSchedule
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecNormalize

from evaluate_policy import machine, run_episodes, summarize, versions
from synthax.env import EnvConfig
from synthax.randomization import RandomizationConfig

VALIDATION_START_SEED = 20000


@dataclass
class TrainConfig:
    """Every training setting; saved in config.json."""

    run_name: str
    total_timesteps: int = 2_000_000
    seed: int = 0
    n_envs: int = 8
    randomization: str = "off"
    learning_rate: float = 3e-4
    lr_schedule: str = "constant"  # linear: decay to 0 over total_timesteps
    n_steps: int = 512  # per environment
    batch_size: int = 256
    n_epochs: int = 10
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_range: float = 0.2
    ent_coef: float = 0.0
    net_arch: list[int] = field(default_factory=lambda: [64, 64])
    torch_threads: int = 1
    vec_normalize: bool = False  # rewards only: the observations are already scaled to [-1, 1]
    checkpoint_freq: int = 250_000
    eval_freq: int = 100_000
    eval_episodes: int = 50
    eval_start_seed: int = VALIDATION_START_SEED


def make_env(env_config: EnvConfig):
    import synthax  # noqa: F401  (registers Synthax-v0 in each worker process)

    torch.set_num_threads(1)
    return Monitor(gym.make("Synthax-v0", config=env_config))


def make_vec_env(env_config: EnvConfig, n_envs: int):
    fns = [partial(make_env, env_config) for _ in range(n_envs)]
    try:
        vec = SubprocVecEnv(fns, start_method="spawn")
        vec.reset()
        return vec
    except (OSError, EOFError, RuntimeError) as err:
        print(f"SubprocVecEnv failed ({err!r}); falling back to DummyVecEnv in this process.", flush=True)
        return DummyVecEnv(fns)


class EpisodeRates(BaseCallback):
    """Success and collision rate over the episodes that ended in each rollout."""

    def __init__(self) -> None:
        super().__init__()
        self.success: list[bool] = []
        self.collided: list[bool] = []

    def _on_step(self) -> bool:
        for done, info in zip(self.locals["dones"], self.locals["infos"]):
            if done:
                self.success.append(bool(info["success"]))
                self.collided.append(bool(info["collided"]))
        return True

    def _on_rollout_end(self) -> None:
        if self.success:
            self.logger.record("rollout/success_rate", float(np.mean(self.success)))
            self.logger.record("rollout/collision_rate", float(np.mean(self.collided)))
            self.success, self.collided = [], []


class Validation(BaseCallback):
    """Evaluate on fixed validation levels; keep the best model (success rate, then mean return)."""

    def __init__(self, env_config: EnvConfig, cfg: TrainConfig, run_dir: Path) -> None:
        super().__init__()
        self.env = gym.make("Synthax-v0", config=env_config)
        self.cfg = cfg
        self.csv = run_dir / "validation.csv"
        self.best_path = run_dir / "best_model"
        self.best = (-1.0, -float("inf"))
        self.last_step = 0
        if self.csv.exists():  # resumed run: recover the best score and the last evaluated step
            with open(self.csv, newline="") as f:
                rows = list(csv.DictReader(f))
            self.best = max(((float(r["success_rate"]), float(r["mean_return"])) for r in rows), default=self.best)
            self.last_step = max((int(r["step"]) for r in rows), default=0)

    def _evaluate(self) -> None:
        c = self.cfg
        seeds = range(c.eval_start_seed, c.eval_start_seed + c.eval_episodes)
        s = summarize(run_episodes(self.model, self.env, seeds, self.model.get_vec_normalize_env()))
        score = (s["success_rate"], s["mean_return"])
        new = not self.csv.exists()
        with open(self.csv, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["step", "success_rate", "collision_rate", "timeout_rate", "mean_return"])
            w.writerow([self.num_timesteps, s["success_rate"], s["collision_rate"], s["timeout_rate"], s["mean_return"]])
        self.logger.record("validation/success_rate", s["success_rate"])
        self.logger.record("validation/collision_rate", s["collision_rate"])
        self.logger.record("validation/mean_return", s["mean_return"])
        self.last_step = self.num_timesteps
        improved = score > self.best
        if improved:
            self.best = score
            self.model.save(self.best_path)
            if (norm := self.model.get_vec_normalize_env()) is not None:
                norm.save(str(self.best_path.parent / "best_vecnormalize.pkl"))
        print(
            f"validation at {self.num_timesteps}: success {s['success_rate']:.1%}, "
            f"collision {s['collision_rate']:.1%}, return {s['mean_return']:.2f}"
            + (" (new best)" if improved else ""),
            flush=True,
        )

    def _on_step(self) -> bool:
        if self.num_timesteps - self.last_step >= self.cfg.eval_freq:
            self._evaluate()
        return True

    def _on_training_end(self) -> None:
        if self.last_step != self.num_timesteps:
            self._evaluate()  # the last interval has no evaluation yet
        self.env.close()


class Tee:
    """Copy console output to train.log."""

    def __init__(self, stream, path: Path) -> None:
        self.stream, self.file = stream, open(path, "a", encoding="utf-8")

    def write(self, text: str) -> int:
        self.file.write(text)
        self.file.flush()
        return self.stream.write(text)

    def flush(self) -> None:
        self.stream.flush()

    def isatty(self) -> bool:
        return False


def git_commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def latest_checkpoint(run_dir: Path) -> tuple[int, Path | None]:
    """(steps, path) of the newest checkpoint, or (0, None)."""
    found = [(int(m.group(1)), p) for p in (run_dir / "checkpoints").glob("model_*_steps.zip")
             if (m := re.fullmatch(r"model_(\d+)_steps\.zip", p.name))]
    return max(found, default=(0, None))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    d = TrainConfig(run_name="")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-name", required=True)
    p.add_argument("--total-timesteps", type=int, default=d.total_timesteps)
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--n-envs", type=int, default=d.n_envs)
    p.add_argument("--randomization", choices=("off", "on"), default=d.randomization,
                   help="on: default registry at k = 1 (for Phase 5)")
    p.add_argument("--resume", action="store_true", help="continue from the newest checkpoint")
    p.add_argument("--vec-normalize", action="store_true", help="normalise rewards with VecNormalize")
    p.add_argument("--runs-dir", default="runs")
    p.add_argument("--checkpoint-freq", type=int, default=d.checkpoint_freq)
    p.add_argument("--eval-freq", type=int, default=d.eval_freq)
    p.add_argument("--eval-episodes", type=int, default=d.eval_episodes)
    p.add_argument("--learning-rate", type=float, default=d.learning_rate, help="start value")
    p.add_argument("--net-arch", type=lambda v: [int(x) for x in v.split(",")], default=d.net_arch,
                   help="hidden layer sizes, comma-separated (default 64,64)")
    p.add_argument("--ent-coef", type=float, default=d.ent_coef, help="PPO entropy coefficient")
    p.add_argument("--lr-schedule", choices=("constant", "linear"), default=d.lr_schedule,
                   help="linear: decay the learning rate to 0 over --total-timesteps")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    run_dir = Path(args.runs_dir) / args.run_name
    if run_dir.exists() and not args.resume:
        sys.exit(f"{run_dir} already exists; choose another --run-name or pass --resume")
    if args.resume and not run_dir.exists():
        sys.exit(f"cannot resume: {run_dir} does not exist")
    ckpt_steps, ckpt = latest_checkpoint(run_dir) if args.resume else (0, None)
    if args.resume and ckpt is None:
        sys.exit(f"cannot resume: no checkpoint in {run_dir / 'checkpoints'}")
    if args.resume and ckpt_steps >= args.total_timesteps:
        sys.exit(f"{ckpt} is already at {ckpt_steps} steps; raise --total-timesteps to continue")
    (run_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(sys.stdout, run_dir / "train.log")

    config_path = run_dir / "config.json"
    entry = {"start_time": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "commit": git_commit()}
    if args.resume:  # settings come from the saved run; only the step budget can change
        saved = json.loads(config_path.read_text())
        cfg = TrainConfig(**saved["train"])
        saved["resumes"] = saved.get("resumes", []) + [{**entry, "total_timesteps": args.total_timesteps}]
        config_path.write_text(json.dumps(saved, indent=2))
        cfg.total_timesteps = args.total_timesteps
    else:
        cfg = TrainConfig(
            run_name=args.run_name, total_timesteps=args.total_timesteps, seed=args.seed, n_envs=args.n_envs,
            randomization=args.randomization, checkpoint_freq=args.checkpoint_freq, eval_freq=args.eval_freq,
            eval_episodes=args.eval_episodes, vec_normalize=args.vec_normalize, lr_schedule=args.lr_schedule,
            learning_rate=args.learning_rate, net_arch=args.net_arch,
            ent_coef=args.ent_coef,
        )
    env_config = EnvConfig(randomization=RandomizationConfig() if cfg.randomization == "on" else None)
    torch.set_num_threads(cfg.torch_threads)
    if not args.resume:
        config_path.write_text(json.dumps({
            "train": asdict(cfg),
            "env": asdict(env_config),
            "seeds": {
                "training": cfg.seed,
                "vector_env_i": f"{cfg.seed} + i for i in 0..{cfg.n_envs - 1}",
                "torch_and_numpy": cfg.seed,
                "validation_levels": [cfg.eval_start_seed, cfg.eval_start_seed + cfg.eval_episodes - 1],
            },
            "versions": versions(),
            "machine": machine(),
            "platform": platform.platform(),
            **entry,
        }, indent=2))

    vec = make_vec_env(env_config, cfg.n_envs)
    if cfg.vec_normalize:
        stats = run_dir / "checkpoints" / f"model_vecnormalize_{ckpt_steps}_steps.pkl"
        vec = (VecNormalize.load(str(stats), vec) if ckpt
               else VecNormalize(vec, norm_obs=False, norm_reward=True, gamma=cfg.gamma))
    if ckpt:
        model = PPO.load(ckpt, env=vec, device="cpu", tensorboard_log=str(run_dir / "tb"))
        model.set_random_seed(cfg.seed + model.num_timesteps)  # the saved RNG state is not restored
        print(f"resuming from {ckpt} at {model.num_timesteps} steps", flush=True)
    else:
        lr = LinearSchedule(cfg.learning_rate, 0.0, 1.0) if cfg.lr_schedule == "linear" else cfg.learning_rate
        model = PPO(
            "MlpPolicy", vec, learning_rate=lr, n_steps=cfg.n_steps, batch_size=cfg.batch_size,
            n_epochs=cfg.n_epochs, gamma=cfg.gamma, gae_lambda=cfg.gae_lambda, clip_range=cfg.clip_range,
            ent_coef=cfg.ent_coef, policy_kwargs={"net_arch": cfg.net_arch}, seed=cfg.seed, device="cpu",
            tensorboard_log=str(run_dir / "tb"), verbose=1,
        )
    callbacks = CallbackList([
        EpisodeRates(),
        CheckpointCallback(save_freq=max(cfg.checkpoint_freq // cfg.n_envs, 1), save_path=str(run_dir / "checkpoints"),
                           name_prefix="model", save_vecnormalize=True),
        Validation(env_config, cfg, run_dir),
    ])
    model.learn(
        total_timesteps=cfg.total_timesteps - model.num_timesteps, callback=callbacks,
        tb_log_name="PPO", reset_num_timesteps=not ckpt,
    )
    model.save(run_dir / "model")
    if cfg.vec_normalize:
        vec.save(str(run_dir / "vecnormalize.pkl"))
    vec.close()
    print(f"done: {model.num_timesteps} steps, model saved to {run_dir / 'model.zip'}", flush=True)


if __name__ == "__main__":
    main()
