"""``NumpyMLP``: a deterministic MLP policy in pure numpy, saved as a weights-only ``.npz``.

The action is the network's output (the policy mean) clipped to the manifest's bounds.
Observations are normalised first when the manifest has ``obs_norm``. Hidden layers use
``tanh`` or ``relu``; the last layer is linear.

File layout (``np.savez``, no pickles): ``manifest`` (the manifest as a JSON string, see
``adapter``), ``activation`` (``tanh`` or ``relu``), and ``w0, b0, ..., w{n-1}, b{n-1}``
with ``w_i`` of shape (inputs, outputs). Reading never unpickles and checks everything
before allocating: at most ``MAX_FILE`` bytes, the zip magic, only the expected entry
names, at most ``MAX_UNPACKED`` bytes once unpacked (zip bombs), every array header
(float or text dtype, sizes that agree with the entry), then shapes that chain from
``obs_dim`` to ``action_dim`` and finite values.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
import zlib
from pathlib import Path
from typing import Any

import numpy as np
from numpy.lib import format as npformat

from .adapter import ModelAdapter, ModelError, validate_manifest

MAX_FILE = 20 * 1024 * 1024  # bytes
MAX_UNPACKED = 64 * 1024 * 1024  # bytes
MAX_LAYERS = 16
MAX_WIDTH = 4096
ACTIVATIONS = {"tanh": np.tanh, "relu": lambda x: np.maximum(x, 0.0)}
_ENTRY = re.compile(r"(manifest|activation|[wb](?:[0-9]|1[0-5]))\.npy")


class NumpyMLP(ModelAdapter):
    def __init__(self, manifest: dict[str, Any], layers: list[tuple[np.ndarray, np.ndarray]], activation: str) -> None:
        self.manifest = validate_manifest(manifest)
        if activation not in ACTIVATIONS:
            raise ModelError(f"activation: expected tanh or relu, got {activation!r}")
        if not 1 <= len(layers) <= MAX_LAYERS:
            raise ModelError(f"layers: expected 1 to {MAX_LAYERS}, got {len(layers)}")
        width = self.manifest["obs_dim"]
        checked = []
        for i, (w, b) in enumerate(layers):
            w, b = np.asarray(w, dtype=np.float64), np.asarray(b, dtype=np.float64)
            out = self.manifest["action_dim"] if i == len(layers) - 1 else (w.shape[1] if w.ndim == 2 else -1)
            if w.shape != (width, out) or not 1 <= out <= MAX_WIDTH:
                raise ModelError(f"w{i}: expected shape ({width}, {out if out > 0 else 'n'}), got {w.shape}")
            if b.shape != (out,):
                raise ModelError(f"b{i}: expected shape ({out},), got {b.shape}")
            if not (np.all(np.isfinite(w)) and np.all(np.isfinite(b))):
                raise ModelError(f"layer {i}: contains NaN or infinity")
            checked.append((w, b))
            width = out
        self.layers = checked
        self.activation = activation
        self.action_dim = self.manifest["action_dim"]
        self.metadata = {**self.manifest, "activation": activation, "layers": [int(w.shape[1]) for w, _ in checked]}
        norm = self.manifest["obs_norm"]
        self._norm = None if norm is None else (np.array(norm["mean"]), np.array(norm["std"]), norm["clip"])
        self._low = np.array(self.manifest["action_low"])
        self._high = np.array(self.manifest["action_high"])

    def act(self, obs: np.ndarray) -> np.ndarray:
        x = np.asarray(obs, dtype=np.float64).reshape(-1)
        if x.shape != (self.manifest["obs_dim"],):
            raise ModelError(f"observation: expected {self.manifest['obs_dim']} values, got {x.size}")
        if self._norm is not None:
            mean, std, clip = self._norm
            x = np.clip((x - mean) / std, -clip, clip)
        f = ACTIVATIONS[self.activation]
        for w, b in self.layers[:-1]:
            x = f(x @ w + b)
        w, b = self.layers[-1]
        return np.clip(x @ w + b, self._low, self._high).astype(np.float32)

    def save(self, path: str | Path) -> None:
        arrays: dict[str, np.ndarray] = {"manifest": np.array(json.dumps(self.manifest)), "activation": np.array(self.activation)}
        for i, (w, b) in enumerate(self.layers):
            arrays[f"w{i}"], arrays[f"b{i}"] = w, b
        with open(path, "wb") as f:
            np.savez(f, **arrays)


def _read_entry(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> np.ndarray:
    with z.open(info) as fh:
        version = npformat.read_magic(fh)
        if version == (1, 0):
            shape, fortran, dtype = npformat.read_array_header_1_0(fh)
        elif version == (2, 0):
            shape, fortran, dtype = npformat.read_array_header_2_0(fh)
        else:
            raise ModelError(f"{info.filename}: unsupported .npy version {version}")
        if dtype.hasobject or dtype.kind not in "fU" or len(shape) > 2:
            raise ModelError(f"{info.filename}: expected a float or text array of at most 2 dimensions, got {dtype} {shape}")
        size = int(np.prod(shape, dtype=np.int64)) * dtype.itemsize
        if size != info.file_size - fh.tell():
            raise ModelError(f"{info.filename}: the array header does not match the data")
        data = fh.read(size)
    return np.frombuffer(data, dtype=dtype).reshape(shape, order="F" if fortran else "C")


def read_npz(data: bytes) -> dict[str, np.ndarray]:
    """The arrays of an ``.npz`` file, checked as described in the module docstring."""
    if len(data) > MAX_FILE:
        raise ModelError(f"file: {len(data)} bytes, at most {MAX_FILE}")
    if not data.startswith(b"PK\x03\x04"):
        raise ModelError("file: not an .npz file (wrong magic bytes)")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > 2 + 2 * MAX_LAYERS:
                raise ModelError(f"file: {len(infos)} entries, at most {2 + 2 * MAX_LAYERS}")
            unpacked = sum(i.file_size for i in infos)
            if unpacked > MAX_UNPACKED:
                raise ModelError(f"file: unpacks to {unpacked} bytes, at most {MAX_UNPACKED}")
            arrays: dict[str, np.ndarray] = {}
            for info in infos:
                m = _ENTRY.fullmatch(info.filename)
                if m is None:
                    raise ModelError(f"file: unexpected entry {info.filename[:80]!r}")
                if m.group(1) in arrays:
                    raise ModelError(f"file: duplicate entry {info.filename!r}")
                arrays[m.group(1)] = _read_entry(z, info)
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError) as e:
        if isinstance(e, ModelError):
            raise
        raise ModelError(f"file: not a readable .npz ({type(e).__name__}: {e})") from None
    return arrays


def _text(arrays: dict[str, np.ndarray], key: str) -> str:
    a = arrays.get(key)
    if a is None:
        raise ModelError(f"{key}: missing")
    if a.dtype.kind != "U" or a.shape != ():
        raise ModelError(f"{key}: expected a text value")
    return str(a[()])


def load_mlp_bytes(data: bytes) -> NumpyMLP:
    arrays = read_npz(data)
    try:
        manifest = json.loads(_text(arrays, "manifest"))
    except json.JSONDecodeError as e:
        raise ModelError(f"manifest: not valid JSON ({e})") from None
    activation = _text(arrays, "activation")
    n = sum(1 for k in arrays if k.startswith("w"))
    expected = {"manifest", "activation", *(f"{c}{i}" for i in range(n) for c in "wb")}
    if set(arrays) != expected:
        raise ModelError(f"{sorted(expected ^ set(arrays))[0]}: missing or out of sequence")
    for key, a in arrays.items():
        if key[0] in "wb" and a.dtype.kind != "f":
            raise ModelError(f"{key}: expected float values")
    return NumpyMLP(manifest, [(arrays[f"w{i}"], arrays[f"b{i}"]) for i in range(n)], activation)


def load_mlp(path: str | Path) -> NumpyMLP:
    """Load a ``.npz`` model file; ``ModelError`` for anything that is not a valid one."""
    path = Path(path)
    size = path.stat().st_size
    if size > MAX_FILE:
        raise ModelError(f"file: {size} bytes, at most {MAX_FILE}")
    return load_mlp_bytes(path.read_bytes())
