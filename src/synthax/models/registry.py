"""``ModelRegistry``: the models a server offers, by id.

=================== ===========================================================
Id                  Model
=================== ===========================================================
``oracle``,         the built-ins (``builtin``)
``random``, ``zero``,
``path``
``policy-file``     the ``--policy-file`` of this server run, if any
``npz:<stem>``      ``<models_dir>/<stem>.npz`` (``NumpyMLP``); stems are letters,
                    digits, ``_`` and ``-``
``run:<run>/<file>`` a training run's weights-only model in ``<runs_dir>/<run>``:
                    ``latest`` (``latest.npz``) or a milestone ``NN_label``
                    (``milestones/NN_label.npz``); not listed by ``entries``
=================== ===========================================================

The folder is created on first use with a ``.gitignore`` that ignores everything in it.
An npz or run id is looked up in folder listings, never joined onto a path. Uploads
(``add``) are validated in memory and saved under a generated name, never the client's.

Models whose manifest names ``Synthax-Goal-v0`` (goal-only cars) drive through
``synthax.sim.goal_seat.GoalDriver``, which builds their own observation in any car
environment. An npz entry carries ``record``: a few fields of the ``<stem>.json`` that
``scripts/train_goal.py`` writes beside its export (map name, steps, ...), when there is one.

``latest(run)`` is the newest model of a training run and the steps of its checkpoint, read afresh on
every call: what a ``model:run:<run>`` driver loads at each reset, so a live view follows the training.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import threading
from pathlib import Path
from typing import Any, Callable

from .adapter import ModelAdapter, ModelError, UnknownModelError
from .builtin import BUILTINS, PROBLEMS
from .numpy_mlp import NumpyMLP, load_mlp, load_mlp_bytes
from .policy_file import PolicyFile

ModelFactory = Callable[[Any, int], ModelAdapter]
NPZ_PREFIX = "npz:"
POLICY_FILE = "policy-file"
RUN_PREFIX = "run:"
GOAL_ENV_ID = "Synthax-Goal-v0"
_STEM = re.compile(r"[A-Za-z0-9_-]{1,64}")
_RUN_NAME = re.compile(r"[A-Za-z0-9_-]{1,40}")
_RUN_ID = re.compile(rf"run:({_RUN_NAME.pattern})/(latest|[0-9]{{2}}_[a-z0-9_]{{1,30}})")
_CHECKPOINT = re.compile(r"model_(\d+)_steps\.zip")
RECORD_KEYS = ("env_id", "obs_dim", "map_name", "map", "map_hash", "steps", "stage", "stage_success", "seed", "created")
MAX_RECORD = 64 * 1024  # bytes of a <stem>.json record read at most


def read_record(path: Path) -> dict[str, Any] | None:
    """The display fields of a model's ``.json`` record, or None."""
    try:
        if not path.is_file() or path.stat().st_size > MAX_RECORD:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {k: data[k] for k in RECORD_KEYS if k in data} if isinstance(data, dict) else None


def _checkpoint_steps(run_dir: Path, latest: Path) -> int | None:
    """The steps of the checkpoint ``latest.npz`` was exported from: the newest ``model_<n>_steps.zip`` of
    ``checkpoints/`` not written after it (``train_goal.py`` saves the zip, then the npz). Names and times
    only; nothing in that folder is loaded."""
    try:
        written = latest.stat().st_mtime_ns
        steps = [int(m.group(1)) for p in (run_dir / "checkpoints").iterdir()
                 if (m := _CHECKPOINT.fullmatch(p.name)) and p.is_file() and p.stat().st_mtime_ns <= written]
    except OSError:
        return None
    return max(steps, default=None)


def model_problem(model: NumpyMLP, env: Any) -> str | None:
    """Why a loaded model cannot drive ``env`` (reset), or None."""
    if model.manifest["env_id"] == GOAL_ENV_ID:
        from synthax.sim.goal_seat import goal_problem

        return goal_problem(model.manifest, env)
    try:
        check_compatible(model.manifest, *env_dims(env))
    except ModelError as e:
        return str(e)
    return None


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
    def __init__(
        self, models_dir: str | Path = "models", policy_file: PolicyFile | None = None, runs_dir: str | Path | None = None,
    ) -> None:
        self.models_dir = Path(models_dir)
        self.policy_file = policy_file
        self.runs_dir = Path(runs_dir) if runs_dir is not None else None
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

    def _run_dir(self, name: str) -> Path | None:
        """A run's folder, found in the listing of the runs folder (never joined from the name)."""
        if self.runs_dir is None or not self.runs_dir.is_dir():
            return None
        return {p.name: p for p in self.runs_dir.iterdir() if p.is_dir()}.get(name)

    def has_run(self, run: Any) -> bool:
        return isinstance(run, str) and bool(_RUN_NAME.fullmatch(run)) and self._run_dir(run) is not None

    def run_file(self, run: str, name: str) -> Path | None:
        """The file ``name`` in a training run's own folder, found in the listings, or None."""
        folder = self._run_dir(run)
        return None if folder is None else {p.name: p for p in folder.iterdir() if p.is_file()}.get(name)

    def _run_file(self, model_id: str) -> Path | None:
        m = _RUN_ID.fullmatch(model_id)
        if m is None:
            return None
        run = self._run_dir(m.group(1))
        folder = None if run is None else run if m.group(2) == "latest" else run / "milestones"
        if folder is None or not folder.is_dir():
            return None
        return {p.name: p for p in folder.iterdir() if p.is_file()}.get(m.group(2) + ".npz")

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
        out = []

        def fit(entry: dict[str, Any], problem: Callable[[], str | None]) -> dict[str, Any]:
            if env is not None:
                reason = problem()
                entry.update(compatible=reason is None, reason=reason)
            return entry

        for mid, cls in BUILTINS.items():
            out.append(fit({"id": mid, "kind": "builtin", **cls.metadata}, lambda mid=mid: PROBLEMS[mid](env) if mid in PROBLEMS else None))
        if self.policy_file is not None:
            out.append(fit({"id": POLICY_FILE, "kind": POLICY_FILE, **self.policy_file.metadata}, lambda: None))
        for mid, path in self._files().items():
            try:
                model = self._load(path)
            except (ModelError, OSError) as e:
                out.append({"id": mid, "kind": "npz", "error": str(e)})
                continue

            meta = {"activation": model.activation, "layers": model.metadata["layers"]}
            record = read_record(path.with_suffix(".json"))
            if record is not None:
                meta["record"] = record
            entry = {"id": mid, "kind": "npz", "name": model.manifest["name"], "manifest": model.manifest, **meta}
            out.append(fit(entry, lambda model=model: model_problem(model, env)))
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
        path = self._run_file(model_id) if model_id.startswith(RUN_PREFIX) else self._files().get(model_id)
        if path is None:
            raise UnknownModelError(f"model: unknown id {model_id[:80]!r}")
        model = self._load(path)
        if model.manifest["env_id"] == GOAL_ENV_ID:
            from synthax.sim.goal_seat import GoalDriver

            return lambda env, seed: GoalDriver(model, env, seed)

        def make(env: Any, seed: int) -> ModelAdapter:
            check_compatible(model.manifest, *env_dims(env))
            return model

        return make

    def latest(self, run: Any) -> tuple[ModelFactory, int | None]:
        """A training run's newest model: the factory of its ``latest.npz``, read again on every call
        (a run still training rewrites it at each checkpoint), and the steps of the checkpoint it was
        exported from, or None. Only that one file of the run is loaded. ``UnknownModelError`` says in
        plain words what is missing."""
        folder = self._run_dir(run) if isinstance(run, str) and _RUN_NAME.fullmatch(run) else None
        if folder is None:
            raise UnknownModelError(f"There is no training run called {str(run)[:40]!r}.")
        path = {p.name: p for p in folder.iterdir() if p.is_file()}.get("latest.npz")
        if path is None:
            raise UnknownModelError(f"The run {run!r} has not saved a model yet. Try again in a minute.")
        return self.factory(f"{RUN_PREFIX}{run}/latest"), _checkpoint_steps(folder, path)

    def add(self, data: bytes) -> str:
        """Validate an uploaded ``.npz`` and save it; returns its id."""
        load_mlp_bytes(data)
        d = self.ensure_dir()
        stem = f"upload-{secrets.token_hex(8)}"
        tmp = d / f".{stem}.part"
        tmp.write_bytes(data)
        os.replace(tmp, d / f"{stem}.npz")
        return NPZ_PREFIX + stem
