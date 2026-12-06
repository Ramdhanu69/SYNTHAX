"""``python -m synthax.server [--port 8000] [--scenes DIR] [--policies DIR] [--models DIR]
[--policy-file FILE.py] [--allow-train]``, or
``python -m synthax.server export-html TRACE.json OUT.html [--scene SCENE.json]`` (see export.py).

Serves the API and the browser client on http://127.0.0.1:PORT/ (loopback only; there is
no option to listen elsewhere). ``--port 0`` picks a free port. Prints one line with the
address once it listens; Ctrl+C stops it.
"""

from __future__ import annotations

import argparse
import sys

from .http_server import HOST, SimServer


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["export-html"]:
        from .export import main as export_main

        return export_main(argv[1:])
    parser = argparse.ArgumentParser(prog="python -m synthax.server")
    parser.add_argument("--port", type=int, default=8000, help="TCP port on 127.0.0.1 (0: any free port)")
    parser.add_argument("--scenes", default="scenes", help="folder of scene files to offer (default: scenes)")
    parser.add_argument("--policies", default=None, help="folder that policy:<path> drivers may load models from")
    parser.add_argument("--models", default="models", help="folder of .npz models and uploads (default: models)")
    parser.add_argument("--policy-file", default=None,
                        help="your own Python file defining act(obs) and optionally reset(); it runs with your rights")
    parser.add_argument("--allow-train", action="store_true",
                        help="let the page start training runs, scripts/train_junction.py and train_goal.py (off by default)")
    parser.add_argument("--verbose", action="store_true", help="log every request")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be 0 to 65535")
    policy_file = None
    if args.policy_file:
        from synthax.models.adapter import ModelError
        from synthax.models.policy_file import PolicyFile

        try:
            policy_file = PolicyFile(args.policy_file)
        except ModelError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
    try:
        server = SimServer(
            port=args.port, scenes_dir=args.scenes, policy_dir=args.policies, quiet=not args.verbose,
            models_dir=args.models, policy_file=policy_file, allow_train=args.allow_train,
        )
    except OSError as e:
        print(f"error: cannot listen on {HOST}:{args.port}: {e}", file=sys.stderr)
        return 1
    print(f"serving on http://{HOST}:{server.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
