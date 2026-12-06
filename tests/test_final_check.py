"""scripts/final_check.py lists every *_check.py script in scripts/."""

from __future__ import annotations

import importlib.util
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def test_final_check_lists_all_check_scripts() -> None:
    spec = importlib.util.spec_from_file_location("final_check", SCRIPTS / "final_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    existing = {p.stem for p in SCRIPTS.glob("*_check.py") if p.stem != "final_check"}
    assert set(module.CHECKS) == existing
