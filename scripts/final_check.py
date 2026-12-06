"""Run every end-to-end check script, then the test suite, and print a pass or fail table.

    python scripts/final_check.py

Each step has its own timeout. Exits 1 if any step failed or timed out.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS = ("app_check", "demo_check", "custom_check", "model_check", "train_check", "drone_check")
CHECK_TIMEOUT_S = 600
PYTEST_TIMEOUT_S = 3600


def steps() -> list[tuple[str, list[str], int]]:
    out = [(name, [sys.executable, f"scripts/{name}.py"], CHECK_TIMEOUT_S) for name in CHECKS]
    out.append(("pytest -q", [sys.executable, "-m", "pytest", "-q"], PYTEST_TIMEOUT_S))
    return out


def run(cmd: list[str], timeout: int) -> tuple[str, float, str]:
    start = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", time.monotonic() - start, ""
    tail = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
    return ("PASS" if proc.returncode == 0 else "FAIL"), time.monotonic() - start, "\n".join(tail)


def main() -> int:
    rows = []
    for name, cmd, timeout in steps():
        print(f"running {name} ...", flush=True)
        status, seconds, tail = run(cmd, timeout)
        if status != "PASS":
            print(tail)
        rows.append((name, status, seconds))
    print("\n| Step | Result | Seconds |\n| --- | --- | --- |")
    for name, status, seconds in rows:
        print(f"| {name} | {status} | {seconds:.0f} |")
    return 0 if all(status == "PASS" for _, status, _ in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
