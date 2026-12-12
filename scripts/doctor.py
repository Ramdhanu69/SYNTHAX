"""Check this computer and this copy of SYNTHAX: a pass or warn table. Exit code 1 only if a required item fails.

python scripts/doctor.py
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parents[1]
MIN_PYTHON = (3, 10)
PORT = 8765
LOW_DISK = 2 * 1024**3  # bytes
REQUIRED = ("numpy", "pybullet", "gymnasium")
OPTIONAL = {"pywebview": "webview", "torch": "torch", "stable-baselines3": "stable_baselines3"}  # dist: module


@dataclass(frozen=True)
class Row:
    name: str
    ok: bool
    detail: str
    required: bool = False

    @property
    def status(self) -> str:
        return "pass" if self.ok else "FAIL" if self.required else "warn"


def version_of(dist: str, module: object = None) -> str:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return str(getattr(module, "__version__", "installed, version unknown"))


def required_version(name: str) -> str:
    """Import a required package (so a broken install fails) and give its version."""
    return version_of(name, importlib.import_module(name))


def optional_version(dist: str) -> str | None:
    """The version of an optional package, or None; never imports it."""
    return None if importlib.util.find_spec(OPTIONAL[dist]) is None else version_of(dist)


def models() -> list[tuple[str, str | None]]:
    """(file name, problem or None) for every ``.npz`` in ``models/``."""
    from synthax.models.numpy_mlp import load_mlp

    out: list[tuple[str, str | None]] = []
    for path in sorted((REPO / "models").glob("*.npz")):
        try:
            load_mlp(path)
            out.append((path.name, None))
        except Exception as e:  # a damaged file must be a row, not a crash
            out.append((path.name, str(e)))
    return out


def custom_maps() -> int:
    return len(list((REPO / "custom_maps").glob("*.json")))


def port_free(port: int) -> bool:
    with socket.socket() as s:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: also notice a listener on 0.0.0.0
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def git() -> str:
    def run(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=20, check=True)
        return done.stdout.strip()

    return f"commit {run('rev-parse', '--short', 'HEAD')}, tag {run('describe', '--tags', '--always')}"


def free_bytes() -> int:
    return shutil.disk_usage(REPO).free


@dataclass(frozen=True)
class Probes:
    python: Callable[[], tuple[int, ...]] = lambda: tuple(sys.version_info[:3])
    required_version: Callable[[str], str] = required_version
    optional_version: Callable[[str], str | None] = optional_version
    models: Callable[[], list[tuple[str, str | None]]] = models
    custom_maps: Callable[[], int] = custom_maps
    port_free: Callable[[int], bool] = port_free
    git: Callable[[], str] = git
    free_bytes: Callable[[], int] = free_bytes


def run_checks(probes: Probes) -> list[Row]:
    version = probes.python()
    rows = [Row("Python", version[:2] >= MIN_PYTHON, ".".join(map(str, version)), required=True)]
    for name in REQUIRED:
        try:
            rows.append(Row(name, True, probes.required_version(name), required=True))
        except Exception as e:  # any import failure is the finding
            rows.append(Row(name, False, f"cannot be imported: {e}", required=True))

    def optional(name: str, check: Callable[[], list[Row]]) -> None:
        try:
            rows.extend(check())
        except Exception as e:  # an optional check never stops the report
            rows.append(Row(name, False, f"could not check: {e}"))

    for dist in OPTIONAL:
        def package(dist: str = dist) -> list[Row]:
            found = probes.optional_version(dist)
            return [Row(dist, found is not None, found or "not installed (optional)")]

        optional(dist, package)

    def model_rows() -> list[Row]:
        found = probes.models()
        if not found:
            return [Row("models", False, "none in models/")]
        return [Row(f"model {n}", p is None, "manifest valid" if p is None else f"invalid: {p}") for n, p in found]

    def port() -> list[Row]:
        free = probes.port_free(PORT)
        return [Row(f"port {PORT}", free, "free" if free else "in use (is the app already running?)")]

    def disk() -> list[Row]:
        free = probes.free_bytes()
        return [Row("disk space", free >= LOW_DISK, f"{free / 1024**3:.1f} GiB free")]

    optional("models", model_rows)
    optional("custom maps", lambda: [Row("custom maps", True, f"{probes.custom_maps()} in custom_maps/")])
    optional("port", port)
    optional("git", lambda: [Row("git", True, probes.git())])
    optional("disk space", disk)
    return rows


def main(argv: list[str] | None = None, probes: Probes | None = None) -> int:
    argparse.ArgumentParser(description="Check this computer and this copy of SYNTHAX.").parse_args(argv)
    rows = run_checks(probes or Probes())
    width = max(len(r.name) for r in rows)
    for r in rows:
        print(f"{r.status:<4}  {r.name:<{width}}  {' '.join(r.detail.split())}")
    failed = sum(r.required and not r.ok for r in rows)
    print(f"\n{failed} required item(s) failed, {sum(not r.required and not r.ok for r in rows)} warning(s).")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
