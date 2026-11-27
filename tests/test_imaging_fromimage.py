"""``scene_from_image``: plan images become valid scenes that rasterize back to the plan."""

import math

import numpy as np
import pytest

from synthax.scene import SceneError, validate_scene
from synthax.scene.imaging.fromimage import scene_from_image
from synthax.scene.imaging.png import write_png
from synthax.scene.raster import occupancy_grid

BOXES = ((20, 60, 30, 50), (100, 140, 120, 180), (10, 90, 150, 158), (82, 90, 100, 158))  # rows, cols


def _plan(h=160, w=200):
    """White floor, dark boxes and an L-shaped wall; ``truth`` is True where dark."""
    img = np.full((h, w, 3), 250, dtype=np.uint8)
    truth = np.zeros((h, w), dtype=bool)
    for r0, r1, c0, c1 in BOXES:
        img[r0:r1, c0:c1] = 15
        truth[r0:r1, c0:c1] = True
    return img, truth


def _iou(a, b):
    return np.count_nonzero(a & b) / max(1, np.count_nonzero(a | b))


def test_round_trip_iou(tmp_path):
    img, truth = _plan()
    path = tmp_path / "plan.png"
    write_png(img, path)
    scene = scene_from_image(path, 10.0, name="plan")
    validate_scene(scene)
    assert scene.bounds.min == pytest.approx((-5.0, -4.0)) and scene.bounds.max == pytest.approx((5.0, 4.0))
    grid = occupancy_grid(scene, resolution=10.0 / 200, inflation=1e-9)  # [i, j] = (x, y)
    back = np.flipud(grid.T)  # to image rows (y down) and columns
    assert back.shape == truth.shape
    assert _iou(back, truth) >= 0.95
    assert all(o.shape == "box" and o.yaw == 0.0 for o in scene.obstacles)
    assert [o.id for o in scene.obstacles] == [f"o{i + 1}" for i in range(len(scene.obstacles))]


def test_markers_set_start_goal_and_heading():
    img, _ = _plan()
    img[130:140, 10:20] = (0, 200, 0)  # start, bottom left
    img[10:20, 180:190] = (230, 10, 10)  # goal, top right
    scene = scene_from_image(img, 10.0)
    x, y, yaw = scene.ego.pose
    gx, gy = scene.ego.goal.position
    assert (x, y) == pytest.approx((-5.0 + 15 * 0.05, 4.0 - 135 * 0.05))
    assert (gx, gy) == pytest.approx((-5.0 + 185 * 0.05, 4.0 - 15 * 0.05))
    assert yaw == pytest.approx(math.atan2(gy - y, gx - x))
    assert not any(o.contains(x, y) or o.contains(gx, gy) for o in scene.obstacles)


def test_defaults_without_markers_are_left_to_right():
    img, _ = _plan()
    scene = scene_from_image(write_png(img), 10.0)
    x, _, yaw = scene.ego.pose
    gx, _ = scene.ego.goal.position
    assert x < -4.0 and gx > 4.0 and abs(yaw) < 0.5


def test_invert_and_gray_input():
    img, _ = _plan()
    gray = 255 - img[:, :, :1]  # light obstacles on a dark floor
    a = scene_from_image(img, 10.0)
    b = scene_from_image(gray, 10.0, dark_is_obstacle=False)
    assert [o.to_dict() for o in a.obstacles] == [o.to_dict() for o in b.obstacles]


def test_bad_inputs():
    img, _ = _plan()
    for bad in (0, -1.0, float("nan"), "10", True):
        with pytest.raises(SceneError, match="width_m"):
            scene_from_image(img, bad)
    with pytest.raises(SceneError, match="no free space"):
        scene_from_image(np.zeros((20, 20, 1), dtype=np.uint8), 2.0)
    with pytest.raises(ValueError):
        scene_from_image(b"not a png", 10.0)


def test_deterministic():
    img, _ = _plan()
    assert scene_from_image(img, 10.0) == scene_from_image(img.copy(), 10.0)
