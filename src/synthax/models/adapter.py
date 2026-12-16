"""The model interface (``ModelAdapter``) and the manifest every saved model carries.

A manifest is a JSON object with exactly these keys:

=============== ==========================================================================
Key             Value
=============== ==========================================================================
``name``        1 to 100 characters
``env_id``      the Gymnasium id it was trained on, 1 to 100 characters
``obs_dim``     observation length, 1 to ``MAX_OBS_DIM``
``action_dim``  action length, 1 to ``MAX_ACTION_DIM``
``action_low``  ``action_dim`` finite numbers
``action_high`` ``action_dim`` finite numbers, each above its ``action_low``
``obs_norm``    null, or ``{"mean": [obs_dim], "std": [obs_dim] (> 0), "clip": > 0}``:
                observations become ``clip((obs - mean) / std, -clip, clip)``
``created``     an ISO 8601 time
``source``      where it came from (``numpy``, ``sb3-ppo``, ...), 1 to 200 characters
``action_std``  optional: ``action_dim`` numbers of 0 to 10, the exploration noise the learner
                practised with. ``act`` never uses it; watching a training run does
=============== ==========================================================================

``validate_manifest`` accepts exactly this and nothing else (booleans are not numbers).
"""

from __future__ import annotations

import datetime
import math
from typing import Any

import numpy as np

MAX_OBS_DIM = 4096
MAX_ACTION_DIM = 64
KEYS = ("name", "env_id", "obs_dim", "action_dim", "action_low", "action_high", "obs_norm", "created", "source")
_TEXT = {"name": 100, "env_id": 100, "source": 200}


class ModelError(ValueError):
    """A model that is malformed, incompatible, or failed while acting."""


class UnknownModelError(ModelError):
    """A model or run id that is not there (the server answers 404 to it)."""


def _number(v: Any) -> bool:
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)


def _vector(m: dict, key: str, n: int, where: str = "") -> list[float]:
    v = m[key]
    if not isinstance(v, list) or len(v) != n or not all(_number(x) for x in v):
        raise ModelError(f"manifest: {where}{key}: expected {n} finite numbers")
    return [float(x) for x in v]


def validate_manifest(m: Any) -> dict[str, Any]:
    """Return a clean copy of a manifest, or raise ``ModelError`` naming the bad key."""
    if not isinstance(m, dict):
        raise ModelError("manifest: expected a JSON object")
    missing = [k for k in KEYS if k not in m]
    if missing:
        raise ModelError(f"manifest: {missing[0]}: required")
    unknown = sorted(set(m) - set(KEYS) - {"action_std"})
    if unknown:
        raise ModelError(f"manifest: {unknown[0]}: unknown key")
    for key, limit in _TEXT.items():
        if not isinstance(m[key], str) or not 1 <= len(m[key]) <= limit:
            raise ModelError(f"manifest: {key}: expected a string of 1 to {limit} characters")
    for key, limit in (("obs_dim", MAX_OBS_DIM), ("action_dim", MAX_ACTION_DIM)):
        v = m[key]
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= limit:
            raise ModelError(f"manifest: {key}: expected an integer 1 to {limit}")
    low = _vector(m, "action_low", m["action_dim"])
    high = _vector(m, "action_high", m["action_dim"])
    if any(h <= lo for lo, h in zip(low, high)):
        raise ModelError("manifest: action_high: every bound must be above its action_low")
    norm = m["obs_norm"]
    if norm is not None:
        if not isinstance(norm, dict) or set(norm) != {"mean", "std", "clip"}:
            raise ModelError("manifest: obs_norm: expected null or an object with mean, std and clip")
        mean = _vector(norm, "mean", m["obs_dim"], "obs_norm.")
        std = _vector(norm, "std", m["obs_dim"], "obs_norm.")
        if any(s <= 0 for s in std):
            raise ModelError("manifest: obs_norm.std: every value must be above 0")
        if not _number(norm["clip"]) or norm["clip"] <= 0:
            raise ModelError("manifest: obs_norm.clip: expected a number above 0")
        norm = {"mean": mean, "std": std, "clip": float(norm["clip"])}
    if not isinstance(m["created"], str):
        raise ModelError("manifest: created: expected an ISO 8601 time")
    try:
        datetime.datetime.fromisoformat(m["created"])
    except ValueError:
        raise ModelError("manifest: created: expected an ISO 8601 time") from None
    extra = {}
    if "action_std" in m:
        extra["action_std"] = _vector(m, "action_std", m["action_dim"])
        if not all(0 <= s <= 10 for s in extra["action_std"]):
            raise ModelError("manifest: action_std: every value must be 0 to 10")
    return {**{k: m[k] for k in KEYS}, "action_low": low, "action_high": high, "obs_norm": norm, **extra}


def now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def checked_action(action: Any, action_dim: int) -> np.ndarray:
    """``action`` as a float32 vector of ``action_dim`` finite values, or ``ModelError``."""
    try:
        a = np.asarray(action, dtype=np.float32).reshape(-1)
    except (TypeError, ValueError) as e:
        raise ModelError(f"action: not a numeric array ({e})") from None
    if a.shape != (action_dim,):
        raise ModelError(f"action: expected {action_dim} values, got {a.size}")
    if not np.all(np.isfinite(a)):
        raise ModelError("action: contains NaN or infinity")
    return a


class ModelAdapter:
    """A policy: ``reset()`` at the start of each episode, ``act(obs)`` for every step.

    Subclasses set ``metadata`` (at least ``name``) and ``action_dim`` and implement ``act``.
    Calling the adapter (``adapter(obs)``) is the guarded form the simulator uses: any
    failure inside ``act`` and any malformed action becomes a ``ModelError``.
    """

    metadata: dict[str, Any]
    action_dim: int

    def reset(self) -> None:
        """Forget anything kept from the previous episode."""

    def act(self, obs: np.ndarray) -> np.ndarray:
        raise NotImplementedError

    def __call__(self, obs: np.ndarray) -> np.ndarray:
        try:
            action = self.act(obs)
        except ModelError:
            raise
        except Exception as e:  # noqa: BLE001  (a model's own bug is reported, not fatal)
            raise ModelError(f"{self.metadata.get('name', 'model')}: {type(e).__name__}: {e}") from e
        return checked_action(action, self.action_dim)
