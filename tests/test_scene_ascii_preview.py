"""Tests for ``synthax.scene.ascii_preview``."""

from __future__ import annotations

from synthax.scene.ascii_preview import render_ascii
from synthax.scene.schema import Bounds, EgoSpec, Goal, Obstacle, Scene, VehicleSpec


def test_render_ascii_exact_small_scene() -> None:
    scene = Scene(
        bounds=Bounds(min=(0.0, 0.0), max=(5.0, 3.0), walls=True),
        ego=EgoSpec(
            vehicle=VehicleSpec(type="diffdrive"),
            pose=(0.5, 1.5, 0.0),
            goal=Goal(position=(4.5, 1.5), radius=0.4),
        ),
        obstacles=(
            Obstacle(id="o1", shape="box", center=(2.5, 1.5), half_extents=(0.4, 0.4)),
        ),
    )
    expected = "\n".join(
        [
            "#######",
            "#.....#",
            "#E.X.G#",
            "#.....#",
            "#######",
        ]
    )
    assert render_ascii(scene, resolution=1.0) == expected
    assert render_ascii(scene, width=5, height=3) == expected


def test_render_ascii_without_walls() -> None:
    scene = Scene(
        bounds=Bounds(min=(0.0, 0.0), max=(3.0, 1.0), walls=False),
        ego=EgoSpec(
            vehicle=VehicleSpec(type="diffdrive"),
            pose=(0.5, 0.5, 0.0),
            goal=Goal(position=(2.5, 0.5), radius=0.2),
        ),
    )
    assert render_ascii(scene, width=3, height=1) == "E.G"
