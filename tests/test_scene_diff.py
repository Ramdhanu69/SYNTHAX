"""Tests for ``synthax.scene.diff``."""

from __future__ import annotations

from dataclasses import replace

from synthax.scene.diff import diff_scenes
from synthax.scene.schema import Bounds, EgoSpec, Goal, Obstacle, Scene, VehicleSpec


def _base_scene() -> Scene:
    return Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(
            vehicle=VehicleSpec(type="diffdrive"),
            pose=(-3.0, 0.0, 0.0),
            goal=Goal(position=(3.0, 0.0), radius=0.4),
        ),
        obstacles=(
            Obstacle(id="o1", shape="box", center=(0.0, 1.0), half_extents=(0.5, 0.5)),
            Obstacle(id="o2", shape="cylinder", center=(0.0, -2.0), radius=0.5),
        ),
    )


def test_diff_identical_scenes() -> None:
    a = _base_scene()
    b = _base_scene()
    d = diff_scenes(a, b)
    assert d.is_identical
    assert d.added == ()
    assert d.removed == ()
    assert d.changed == ()
    assert d.summary == "No differences."


def test_diff_one_moved_object() -> None:
    a = _base_scene()
    moved_o1 = replace(a.obstacles[0], center=(1.0, 1.0))
    b = replace(a, obstacles=(moved_o1, a.obstacles[1]))
    d = diff_scenes(a, b)
    assert not d.is_identical
    assert d.added == ()
    assert d.removed == ()
    assert len(d.changed) == 1
    c = d.changed[0]
    assert c.kind == "obstacle"
    assert c.id == "o1"
    assert c.changed_fields == ("center",)
    assert "o1" in d.summary
    assert "center" in d.summary


def test_diff_one_removed_object() -> None:
    a = _base_scene()
    b = replace(a, obstacles=(a.obstacles[0],))
    d = diff_scenes(a, b)
    assert not d.is_identical
    assert d.added == ()
    assert d.changed == ()
    assert len(d.removed) == 1
    r = d.removed[0]
    assert r.kind == "obstacle"
    assert r.id == "o2"
    assert "- obstacle o2" in d.summary
