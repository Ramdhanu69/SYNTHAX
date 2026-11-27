"""``synthax.scene.imaging.mask``: gray conversion, Otsu threshold, obstacle mask."""

import numpy as np
import pytest

from synthax.scene.imaging.mask import obstacle_mask, otsu_threshold, to_gray


def _plan(h=40, w=60):
    img = np.full((h, w, 3), 240, dtype=np.uint8)
    img[5:15, 10:30] = 20
    img[25:35, 40:55] = 35
    truth = np.zeros((h, w), dtype=bool)
    truth[5:15, 10:30] = True
    truth[25:35, 40:55] = True
    return img, truth


def test_gray_conversion():
    rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], dtype=np.uint8)
    assert to_gray(rgb).tolist() == [[76, 150, 29, 255]]
    rgba = np.array([[[0, 0, 0, 0], [0, 0, 0, 255]]], dtype=np.uint8)
    assert to_gray(rgba).tolist() == [[255, 0]]  # transparent counts as white floor
    assert to_gray(np.array([[7, 9]], dtype=np.uint8)).tolist() == [[7, 9]]
    with pytest.raises(ValueError):
        to_gray(np.zeros((2, 2, 2), dtype=np.uint8))


def test_otsu_splits_two_levels_between_them():
    gray = np.array([[30] * 50 + [200] * 50], dtype=np.uint8)
    t = otsu_threshold(gray)
    assert 30 <= t < 200
    assert otsu_threshold(np.full((4, 4), 90, dtype=np.uint8)) == 127


def test_mask_finds_dark_obstacles_even_with_noise():
    img, truth = _plan()
    noisy = np.clip(img.astype(int) + np.random.default_rng(0).integers(-15, 16, img.shape), 0, 255).astype(np.uint8)
    assert np.array_equal(obstacle_mask(img), truth)
    assert np.array_equal(obstacle_mask(noisy), truth)


def test_invert_and_fixed_threshold():
    img, truth = _plan()
    assert np.array_equal(obstacle_mask(255 - img, dark_is_obstacle=False), truth)
    assert np.array_equal(obstacle_mask(img, threshold=100), truth)
    assert not obstacle_mask(img, threshold=0).any()
    with pytest.raises(ValueError):
        obstacle_mask(img, threshold=300)


def test_uniform_images():
    assert not obstacle_mask(np.full((5, 5), 255, dtype=np.uint8)).any()
    assert obstacle_mask(np.zeros((5, 5), dtype=np.uint8)).all()


def test_open_mask_removes_slivers_and_keeps_thick_parts():
    from synthax.scene.imaging.mask import open_mask

    m = np.zeros((20, 30), dtype=bool)
    m[2:12, 2:12] = True  # 10 x 10 block
    m[15, 0:30] = True  # 1 px line
    m[0:20, 20:22] = True  # 2 px bar
    opened = open_mask(m, 3)
    expected = np.zeros_like(m)
    expected[2:12, 2:12] = True
    assert np.array_equal(opened, expected)
    two = m.copy()
    two[15, :20] = two[15, 22:] = False  # the line goes, its crossing with the 2 px bar stays
    assert np.array_equal(open_mask(m, 2), two)
    assert np.array_equal(open_mask(m, 1), m)
    assert not open_mask(m, 40).any()
