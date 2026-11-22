"""Train a PPO car on Synthax-Junction-v0.

    python scripts/train_junction.py --run-name car_a_v1 --total-timesteps 2000000 --seed 0 \
        --randomization off --traffic-levels 0,1,2

Writes runs/<run-name>/: config.json, tb/, checkpoints/ (with VecNormalize statistics),
best_model.zip and best_vecnormalize.pkl (chosen on validation levels 50000 to 50099 with
the traffic levels cycled, in the run's own world), model.zip and vecnormalize.pkl (final),
validation.csv and train.log. --resume continues from the newest checkpoint of a run.
"""

from __future__ import annotations

import argparse
import datetime
import json
import platform
import sys
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path

import gymnasium as gym
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import CallbackList, CheckpointCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.utils import LinearSchedule
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecNormalize

from evaluate_policy import machine, versions
from synthax.env import EnvConfig
from synthax.randomization import RandomizationConfig
from synthax.sim.car_env import junction_config
from synthax.sim.junction_env import JunctionEnv
from train import EpisodeRates, Tee, TrainConfig, Validation, git_commit, latest_checkpoint

VALIDATION_START_SEED = 50000


@dataclass
class JunctionTrainConfig(TrainConfig):
    """``TrainConfig`` with the junction defaults; saved in config.json."""

    lr_schedule: str = "linear"
    vec_normalize: bool = True  # rewards only
    eval_freq: int = 250_000
    eval_episodes: int = 100
    eval_start_seed: int = VALIDATION_START_SEED
    traffic_levels: list[int] = field(default_factory=lambda: [0, 1, 2])


def make_env(env_config: EnvConfig, levels: tuple[int, ...]):
    import synthax.sim  # noqa: F401  (registers Synthax-Junction-v0 in each worker process)

    torch.set_num_threads(1)
    return Monitor(gym.make("Synthax-Junction-v0", traffic_level=levels, config=env_config))


def make_vec_env(env_config: EnvConfig, levels: tuple[int, ...], n_envs: int):
    fns = [partial(make_env, env_config, levels) for _ in range(n_envs)]
    try:
        vec = SubprocVecEnv(fns, start_method="spawn")
        vec.reset()
        return vec
    except (OSError, EOFError, RuntimeError) as err:
        print(f"SubprocVecEnv failed ({err!r}); falling back to DummyVecEnv in this process.", flush=True)
        return DummyVecEnv(fns)


class JunctionValidation(Validation):
    """``train.py``'s validation (CSV, best model by success then mean return) on the junction."""

    def __init__(self, env: gym.Env, cfg: JunctionTrainConfig, run_dir: Path) -> None:
        super().__init__(EnvConfig(), cfg, run_dir)
        self.env.close()  # the parent builds a Synthax-v0 environment; validate on the junction instead
        self.env = env


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    d = JunctionTrainConfig(run_name="")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-name", required=True)
    p.add_argument("--total-timesteps", type=int, default=d.total_timesteps)
    p.add_argument("--seed", type=int, default=d.seed)
    p.add_argument("--randomization", choices=("off", "on"), default=d.randomization,
                   help="on: default registry at k = 1")
    p.add_argument("--traffic-levels", type=lambda v: [int(x) for x in v.split(",")], default=d.traffic_levels,
                   help="comma-separated, cycled by level seed (default 0,1,2)")
    p.add_argument("--resume", action="store_true", help="continue from the newest checkpoint")
    p.add_argument("--n-envs", type=int, default=d.n_envs)
    p.add_argument("--runs-dir", default="runs")
    p.add_argument("--checkpoint-freq", type=int, default=d.checkpoint_freq)
    p.add_argument("--eval-freq", type=int, default=d.eval_freq)
    p.add_argument("--eval-episodes", type=int, default=d.eval_episodes)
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
        cfg = JunctionTrainConfig(**saved["train"])
        saved["resumes"] = saved.get("resumes", []) + [{**entry, "total_timesteps": args.total_timesteps}]
        config_path.write_text(json.dumps(saved, indent=2))
        cfg.total_timesteps = args.total_timesteps
    else:
        cfg = JunctionTrainConfig(
            run_name=args.run_name, total_timesteps=args.total_timesteps, seed=args.seed, n_envs=args.n_envs,
            randomization=args.randomization, traffic_levels=args.traffic_levels,
            checkpoint_freq=args.checkpoint_freq, eval_freq=args.eval_freq, eval_episodes=args.eval_episodes,
        )
    env_config = junction_config(randomization=RandomizationConfig() if cfg.randomization == "on" else None)
    levels = tuple(cfg.traffic_levels)
    torch.set_num_threads(cfg.torch_threads)
    if not args.resume:
        config_path.write_text(json.dumps({
            "train": asdict(cfg),
            "env": asdict(env_config),
            "env_id": "Synthax-Junction-v0",
            "seeds": {
                "training": cfg.seed,
                "vector_env_i": f"{cfg.seed} + i for i in 0..{cfg.n_envs - 1}",
                "torch_and_numpy": cfg.seed,
                "training_levels": "drawn per episode by each environment from its own generator (0 to 2^31 - 2)",
                "validation_levels": [cfg.eval_start_seed, cfg.eval_start_seed + cfg.eval_episodes - 1],
                "validation_env_seed": "equal to the level seed",
                "traffic_levels": "cycled by level seed: traffic_levels[level_seed % len(traffic_levels)]",
            },
            "versions": versions(),
            "machine": machine(),
            "platform": platform.platform(),
            **entry,
        }, indent=2))

    vec = make_vec_env(env_config, levels, cfg.n_envs)
    stats = run_dir / "checkpoints" / f"model_vecnormalize_{ckpt_steps}_steps.pkl"
    vec = (VecNormalize.load(str(stats), vec) if ckpt
           else VecNormalize(vec, norm_obs=False, norm_reward=True, gamma=cfg.gamma))
    if ckpt:
        model = PPO.load(ckpt, env=vec, device="cpu", tensorboard_log=str(run_dir / "tb"))
        model.set_random_seed(cfg.seed + model.num_timesteps)  # the saved RNG state is not restored
        print(f"resuming from {ckpt} at {model.num_timesteps} steps", flush=True)
    else:
        model = PPO(
            "MlpPolicy", vec, learning_rate=LinearSchedule(cfg.learning_rate, 0.0, 1.0), n_steps=cfg.n_steps,
            batch_size=cfg.batch_size, n_epochs=cfg.n_epochs, gamma=cfg.gamma, gae_lambda=cfg.gae_lambda,
            clip_range=cfg.clip_range, ent_coef=cfg.ent_coef, policy_kwargs={"net_arch": cfg.net_arch},
            seed=cfg.seed, device="cpu", tensorboard_log=str(run_dir / "tb"), verbose=1,
        )
    callbacks = CallbackList([
        EpisodeRates(),
        CheckpointCallback(save_freq=max(cfg.checkpoint_freq // cfg.n_envs, 1), save_path=str(run_dir / "checkpoints"),
                           name_prefix="model", save_vecnormalize=True),
        JunctionValidation(JunctionEnv(levels, config=env_config), cfg, run_dir),
    ])
    model.learn(
        total_timesteps=cfg.total_timesteps - model.num_timesteps, callback=callbacks,
        tb_log_name="PPO", reset_num_timesteps=not ckpt,
    )
    model.save(run_dir / "model")
    vec.save(str(run_dir / "vecnormalize.pkl"))
    vec.close()
    print(f"done: {model.num_timesteps} steps, model saved to {run_dir / 'model.zip'}", flush=True)


if __name__ == "__main__":
    main()
