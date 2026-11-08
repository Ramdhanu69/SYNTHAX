"""Level solvability: shared grid, ensure_solvable, obstacle warning, layout regression."""

import hashlib
import json
import warnings
from pathlib import Path

import pytest

from synthax.engine import generate_level
from synthax.engine.grid import plan_level


def layout_hash(seed: int) -> str:
    return hashlib.sha256(repr(generate_level(seed)).encode()).hexdigest()[:16]


def test_default_layouts_unchanged_for_seeds_0_to_99():
    """Hashes were recorded from the Phase 1 generator, before ensure_solvable existed."""
    expected = json.loads((Path(__file__).parent / "layout_hashes.json").read_text())
    changed = [s for s in range(100) if layout_hash(s) != expected[str(s)]]
    assert changed == []


@pytest.mark.parametrize("arena, n_obstacles", [(10.0, 12), (10.0, 20), (6.0, 6), (6.0, 12), (4.0, 20)])
def test_dense_settings_always_have_a_route(arena, n_obstacles):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # small arenas legitimately place fewer obstacles
        for seed in range(30):
            level = generate_level(seed, arena_size=arena, n_obstacles=n_obstacles)
            assert plan_level(level) is not None


def test_redraw_is_deterministic():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        a = generate_level(3, arena_size=6.0, n_obstacles=6)
        b = generate_level(3, arena_size=6.0, n_obstacles=6)
    assert a == b


def test_ensure_solvable_changes_only_unsolvable_levels():
    raw = [generate_level(s, n_obstacles=20, ensure_solvable=False) for s in range(30)]
    fixed = [generate_level(s, n_obstacles=20) for s in range(30)]
    assert any(plan_level(r) is None for r in raw)  # the test is meaningful
    for r, f in zip(raw, fixed):
        assert (r == f) == (plan_level(r) is not None)


def test_warns_when_fewer_obstacles_fit():
    with pytest.warns(UserWarning, match="obstacles fit"):
        generate_level(0, arena_size=4.0, n_obstacles=6)


def test_no_warning_when_all_obstacles_fit():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        generate_level(0)


def test_gives_up_with_actionable_error(monkeypatch):
    monkeypatch.setattr("synthax.engine.levels.plan_level", lambda level: None)
    with pytest.raises(ValueError, match="reduce n_obstacles or enlarge arena_size"):
        generate_level(0)
