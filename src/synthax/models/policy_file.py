"""A user's own Python policy file, loaded only from the server's command line (local trust).

    python -m synthax.server --policy-file my_policy.py

The file defines ``act(obs) -> action`` and may define ``reset()`` (called at the start of
every episode). It is imported once, when the server starts, so it runs with the server's
rights: never load a file you did not write or read. The HTTP API cannot load or upload
one. Each call runs in a helper thread and may take at most ``timeout`` seconds; a call
that overruns leaves that thread behind, so the model refuses every later call (restart
the server). Exceptions and malformed actions become ``ModelError``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import threading
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .adapter import ModelAdapter, ModelError

DEFAULT_TIMEOUT = 1.0  # s per call


class PolicyFile:
    """The loaded file. ``PolicyFile(path)(env, seed)`` gives an adapter for an environment."""

    def __init__(self, path: str | Path, timeout: float = DEFAULT_TIMEOUT) -> None:
        path = Path(path).resolve()
        if path.suffix != ".py" or not path.is_file():
            raise ModelError(f"policy file: expected an existing .py file, got {str(path)!r}")
        name = "synthax_policy_" + hashlib.sha1(str(path).encode()).hexdigest()[:12]
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ModelError(f"policy file: cannot import {path}")
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as e:  # noqa: BLE001  (report any failure of the user's file at start-up)
            raise ModelError(f"policy file {path.name}: importing it raised {type(e).__name__}: {e}") from e
        self.act = getattr(module, "act", None)
        self.reset = getattr(module, "reset", None)
        if not callable(self.act):
            raise ModelError(f"policy file {path.name}: it must define act(obs)")
        if self.reset is not None and not callable(self.reset):
            raise ModelError(f"policy file {path.name}: reset must be a function")
        self.path, self.timeout, self.hung = path, timeout, False
        self.metadata = {"name": path.name, "description": f"Python policy file {path}", "source": "policy-file"}

    def __call__(self, env: Any, seed: int) -> PolicyFileModel:
        return PolicyFileModel(self, int(env.action_space.shape[0]))

    def call(self, fn: Callable[..., Any], *args: Any) -> Any:
        if self.hung:
            raise ModelError(f"policy file {self.path.name}: an earlier call timed out; restart the server")
        box: dict[str, Any] = {}

        def run() -> None:
            try:
                box["value"] = fn(*args)
            except BaseException as e:  # noqa: BLE001  (even SystemExit must not end the server)
                box["error"] = e

        thread = threading.Thread(target=run, name="policy-file", daemon=True)
        thread.start()
        thread.join(self.timeout)
        if thread.is_alive():
            self.hung = True
            raise ModelError(f"policy file {self.path.name}: {fn.__name__} took longer than {self.timeout} s")
        if "error" in box:
            e = box["error"]
            raise ModelError(f"policy file {self.path.name}: {fn.__name__} raised {type(e).__name__}: {e}")
        return box["value"]


class PolicyFileModel(ModelAdapter):
    def __init__(self, owner: PolicyFile, action_dim: int) -> None:
        self.owner, self.action_dim, self.metadata = owner, action_dim, owner.metadata

    def reset(self) -> None:
        if self.owner.reset is not None:
            self.owner.call(self.owner.reset)

    def act(self, obs: np.ndarray) -> np.ndarray:
        return self.owner.call(self.owner.act, np.array(obs, copy=True))
