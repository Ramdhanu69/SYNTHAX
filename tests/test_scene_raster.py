"""Scene occupancy grid and route planning."""

from dataclasses import replace

import numpy as np
import pytest

from synthax.engine import generate_level
from synthax.engine.grid import occupancy_grid as level_grid
from synthax.engine.grid import plan_level
from synthax.scene import Bounds, Obstacle, Scene
from synthax.scene.convert import level_to_scene
from synthax.scene.raster import cell_to_world, grid_shape, occupancy_grid, plan_route, world_to_cell
from test_scene_schema import DOC


def _scene(bounds, obstacles, walls=False):
    base = Scene.from_dict(DOC)
    return replace(base, bounds=Bounds(*bounds, walls=walls), obstacles=tuple(obstacles))


def _cells(grid):
    return {(int(i), int(j)) for i, j in zip(*np.nonzero(grid))}


@pytest.mark.parametrize("seed", range(100))
def test_grid_and_route_match_engine(seed):
    level = generate_level(seed)
    scene = level_to_scene(level)
    assert np.array_equal(occupancy_grid(scene), level_grid(level))
    ego = scene.ego
    route = plan_route(scene, ego.pose[:2], ego.goal.position)
    assert route == plan_level(level)  # same cells, so same length


def test_rotated_box_on_a_hand_computed_grid():
    # 4 x 4 cells of 0.5 m, centres at -0.75, -0.25, 0.25, 0.75. A box 0.2 m wide and 1.6 m tall
    # (half extents 0.8 and 0.1, turned 90 degrees) blocks the two middle columns within 0.2 m.
    box = Obstacle(id="b", shape="box", center=(0.0, 0.0), half_extents=(0.8, 0.1), yaw=np.pi / 2)
    scene = _scene(((-1.0, -1.0), (1.0, 1.0)), [box])
    blocked = occupancy_grid(scene, resolution=0.5, inflation=0.2)
    assert _cells(blocked) == {(i, j) for i in (1, 2) for j in range(4)}
    flat = replace(box, yaw=0.0)
    blocked = occupancy_grid(_scene(((-1.0, -1.0), (1.0, 1.0)), [flat]), resolution=0.5, inflation=0.2)
    assert _cells(blocked) == {(i, j) for i in range(4) for j in (1, 2)}


def test_cylinder_on_a_hand_computed_grid():
    cyl = Obstacle(id="c", shape="cylinder", center=(0.25, 0.25), radius=0.1)
    scene = _scene(((-1.0, -1.0), (1.0, 1.0)), [cyl])
    assert _cells(occupancy_grid(scene, resolution=0.5, inflation=0.1)) == {(2, 2)}
    # neighbours are 0.5 m away, 0.4 m from the surface
    assert _cells(occupancy_grid(scene, resolution=0.5, inflation=0.45)) == {(2, 2), (1, 2), (3, 2), (2, 1), (2, 3)}


def test_non_square_bounds_and_cell_conversion():
    scene = _scene(((-2.0, -1.0), (2.0, 1.0)), [])
    assert grid_shape(scene.bounds, 0.5) == (8, 4)
    assert occupancy_grid(scene, resolution=0.5).shape == (8, 4)
    assert world_to_cell(-1.9, 0.9, scene.bounds, 0.5) == (0, 3)
    assert cell_to_world((0, 3), scene.bounds, 0.5) == (-1.75, 0.75)


def test_no_route_when_a_wall_splits_the_scene():
    wall = Obstacle(id="w", shape="box", center=(0.0, 0.0), half_extents=(0.1, 1.5))
    scene = _scene(((-2.0, -1.0), (2.0, 1.0)), [wall])
    assert plan_route(scene, (-1.5, 0.0), (1.5, 0.0)) is None
    assert plan_route(scene, (-1.5, 0.0), (-1.0, 0.5)) is not None
