"""``ModelRegistry``: the models a server offers, by id.

=================== ===========================================================
Id                  Model
=================== ===========================================================
``oracle``,         the built-ins (``builtin``)
``random``, ``zero``
``policy-file``     the ``--policy-file`` of this server run, if any
``npz:<stem>``      ``<models_dir>/<stem>.npz`` (``NumpyMLP``); stems are letters,
                    digits, ``_`` and ``-``
=================== ===========================================================

The folder is created on first use with a ``.gitignore`` that ignores everything in it.
An npz id is looked up in the folder listing, never joined onto a path. Uploads
(``add``) are validated in memory and saved under a generated name, never the client's.
"""

from __future__ import annotations

import os
import re
import secrets
import threading
from pathlib import Path
from typing import Any, Callable

from .adapter import ModelAdapter, ModelError
from .builtin import BUILTINS, oracle_problem
from .numpy_mlp import NumpyMLP, load_mlp, load_mlp_bytes
from .policy_file import PolicyFile

ModelFactory = Callable[[Any, int], ModelAdapter]
NPZ_PREFIX = "npz:"
POLICY_FILE = "policy-file"
_STEM = re.compile(r"[A-Za-z0-9_-]{1,64}")


def env_dims(env: Any) -> tuple[int, int]:
    """(observation length, action length) of an environment with flat Box spaces."""
    return int(env.observation_space.shape[0]), int(env.action_space.shape[0])


def check_compatible(manifest: dict[str, Any], obs_dim: int, action_dim: int) -> None:
    """``ModelError`` saying what differs when a model does not fit these sizes."""
    problems = []
    if manifest["obs_dim"] != obs_dim:
        problems.append(f"it observes {manifest['obs_dim']} values but this environment gives {obs_dim}")
    if manifest["action_dim"] != action_dim:
        problems.append(f"it outputs {manifest['action_dim']} actions but this environment takes {action_dim}")
    if problems:
        raise ModelError(f"model {manifest['name']!r} ({manifest['env_id']}) does not fit: " + "; ".join(problems))


class ModelRegistry:
    def __init__(self, models_dir: str | Path = "models", policy_file: PolicyFile | None = None) -> None:
        self.models_dir = Path(models_dir)
        self.policy_file = policy_file
        self._cache: dict[Path, tuple[tuple[int, int], NumpyMLP | ModelError]] = {}
        self._lock = threading.Lock()

    def ensure_dir(self) -> Path:
        if not self.models_dir.is_dir():
            self.models_dir.mkdir(parents=True)
            (self.models_dir / ".gitignore").write_text("*\n!.gitignore\n")
        return self.models_dir

    def _files(self) -> dict[str, Path]:
        d = self.ensure_dir()
        return {NPZ_PREFIX + p.stem: p for p in sorted(d.glob("*.npz")) if p.is_file() and _STEM.fullmatch(p.stem)}

    def _load(self, path: Path) -> NumpyMLP:
        """The model in a file, cached until the file changes; ``ModelError`` if invalid."""
        st = path.stat()
        key = (st.st_mtime_ns, st.st_size)
        with self._lock:
            hit = self._cache.get(path)
        if hit is None or hit[0] != key:
            try:
                value: NumpyMLP | ModelError = load_mlp(path)
            except ModelError as e:
                value = e
            hit = (key, value)
            with self._lock:
                self._cache[path] = hit
        if isinstance(hit[1], ModelError):
            raise hit[1]
        return hit[1]

    def entries(self, env: Any = None) -> list[dict[str, Any]]:
        """Every model with its metadata; with a (reset) ``env``, ``compatible`` and ``reason``."""
        dims = env_dims(env) if env is not None else None
        out = []

        def fit(entry: dict[str, Any], problem: Callable[[], str | None]) -> dict[str, Any]:
            if env is not None:
                reason = problem()
                entry.update(compatible=reason is None, reason=reason)
            return entry

        for mid, cls in BUILTINS.items():
            out.append(fit({"id": mid, "kind": "builtin", **cls.metadata}, lambda mid=mid: oracle_problem(env) if mid == "oracle" else None))
        if self.policy_file is not None:
            out.append(fit({"id": POLICY_FILE, "kind": POLICY_FILE, **self.policy_file.metadata}, lambda: None))
        for mid, path in self._files().items():
            try:
                model = self._load(path)
            except (ModelError, OSError) as e:
                out.append({"id": mid, "kind": "npz", "error": str(e)})
                continue

            def problem(model: NumpyMLP = model) -> str | None:
                try:
                    check_compatible(model.manifest, *dims)  # type: ignore[misc]
                except ModelError as e:
                    return str(e)
                return None

            meta = {"activation": model.activation, "layers": model.metadata["layers"]}
            out.append(fit({"id": mid, "kind": "npz", "name": model.manifest["name"], "manifest": model.manifest, **meta}, problem))
        return out

    def factory(self, model_id: Any) -> ModelFactory:
        """``(env, seed) -> adapter`` for an id; ``ModelError`` for an unknown or invalid one.
        The adapter checks that the model fits the environment when it is made."""
        if not isinstance(model_id, str):
            raise ModelError(f"model: expected a string id, got {model_id!r}")
        if model_id in BUILTINS:
            return BUILTINS[model_id]
        if model_id == POLICY_FILE:
            if self.policy_file is None:
                raise ModelError("model: this server was started without --policy-file")
            return self.policy_file
        path = self._files().get(model_id)
        if path is None:
            raise ModelError(f"model: unknown id {model_id[:80]!r}")
        model = self._load(path)

        def make(env: Any, seed: int) -> ModelAdapter:
            check_compatible(model.manifest, *env_dims(env))
            return model

        return make

    def add(self, data: bytes) -> str:
        """Validate an uploaded ``.npz`` and save it; returns its id."""
        load_mlp_bytes(data)
        d = self.ensure_dir()
        stem = f"upload-{secrets.token_hex(8)}"
        tmp = d / f".{stem}.part"
        tmp.write_bytes(data)
        os.replace(tmp, d / f"{stem}.npz")
        return NPZ_PREFIX + stem
