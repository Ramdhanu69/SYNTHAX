"""Tests for ``synthax.scene.stats``."""

from __future__ import annotations

import math
from pathlib import Path

from synthax.scene.io import load_scene
from synthax.scene.schema import Bounds, EgoSpec, Goal, Obstacle, Scene, VehicleSpec
from synthax.scene.stats import SceneStats, scene_stats

SCENES_DIR = Path(__file__).resolve().parents[1] / "scenes"


def test_scene_stats_on_repo_scenes() -> None:
    scene_files = sorted(SCENES_DIR.glob("*.json"))
    assert len(scene_files) >= 3
    for path in scene_files:
        scene = load_scene(path)
        st = scene_stats(scene)
        assert isinstance(st, SceneStats)
        assert st.counts["obstacles"] == len(scene.obstacles)
        assert st.counts["boxes"] + st.counts["cylinders"] == len(scene.obstacles)
        assert st.counts["actors"] == len(scene.actors)
        assert st.counts["paths"] == len(scene.paths)
        assert st.total_area > 0.0
        assert 0.0 <= st.free_area <= st.total_area
        assert 0.0 <= st.obstacle_density <= 1.0
        assert st.bounding_box == (scene.bounds.min, scene.bounds.max)


def test_scene_stats_exact_values() -> None:
    scene = Scene(
        bounds=Bounds(min=(0.0, 0.0), max=(10.0, 5.0), walls=True),
        ego=EgoSpec(vehicle=VehicleSpec(type="diffdrive"), pose=(1.0, 1.0, 0.0), goal=Goal((9.0, 4.0), 0.5)),
        obstacles=(
            Obstacle(id="b1", shape="box", center=(5.0, 2.5), half_extents=(1.0, 0.5)),
            Obstacle(id="c1", shape="cylinder", center=(3.0, 2.5), radius=1.0),
        ),
    )
    st = scene_stats(scene)
    expected_obs = 4.0 * 1.0 * 0.5 + math.pi * 1.0 * 1.0
    assert st.total_area == 50.0
    assert math.isclose(st.obstacle_area, expected_obs)
    assert math.isclose(st.free_area, 50.0 - expected_obs)
    assert math.isclose(st.obstacle_density, expected_obs / 50.0)
    assert st.counts == {
        "obstacles": 2,
        "boxes": 1,
        "cylinders": 1,
        "actors": 0,
        "paths": 0,
        "boundary_walls": 4,
    }
    d = st.to_dict()
    assert d["bounding_box"] == [[0.0, 0.0], [10.0, 5.0]]
