"""Export a trained Stable-Baselines3 PPO model to the weights-only .npz the live server loads.

    python scripts/export_model.py runs/car_a_v1/best_model.zip
    python scripts/export_model.py runs/car_a_v1/model.zip --vecnormalize runs/car_a_v1/vecnormalize.pkl \
        --out models/car_a_v1.npz --name "car A v1"

The VecNormalize statistics saved next to the model are found as the training script names
them unless --vecnormalize or --no-vecnormalize is given. The default output is
models/<run folder>_<model stem>.npz. Needs torch and stable-baselines3.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from synthax.models.adapter import ModelError
from synthax.models.sb3_export import export_ppo
from synthax.server.drivers import vecnormalize_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("model", help="the PPO .zip file")
    parser.add_argument("--vecnormalize", help="VecNormalize statistics (.pkl)")
    parser.add_argument("--no-vecnormalize", action="store_true", help="do not look for statistics next to the model")
    parser.add_argument("--out", help="output .npz (default models/<run folder>_<model stem>.npz)")
    parser.add_argument("--name", help="the model's display name (default <run folder>/<model stem>)")
    parser.add_argument("--env-id", default="Synthax-Junction-v0")
    args = parser.parse_args(argv)

    model = Path(args.model)
    if not model.is_file():
        parser.error(f"no model file at {model}")
    stats = None if args.no_vecnormalize else (Path(args.vecnormalize) if args.vecnormalize else vecnormalize_path(model))
    out = Path(args.out or Path("models") / f"{model.parent.name}_{model.stem}.npz")
    if out.suffix != ".npz":
        parser.error("--out must end in .npz")
    try:
        mlp = export_ppo(model, stats, args.name or f"{model.parent.name}/{model.stem}", args.env_id)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    mlp.save(out)
    m = mlp.manifest
    print(f"{out}: {m['name']}, obs {m['obs_dim']}, actions {m['action_dim']}, layers {mlp.metadata['layers']}, "
          f"{mlp.activation}, observation statistics {'from ' + str(stats) if m['obs_norm'] else 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
