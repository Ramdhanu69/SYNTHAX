"""``synthax.scene.imaging.markers``: green start and red goal blobs."""

import math

import numpy as np
import pytest

from synthax.scene.imaging.markers import colour_masks, find_markers


def _canvas(h=50, w=80):
    return np.full((h, w, 3), 255, dtype=np.uint8)


def test_centroids_and_heading_toward_the_goal():
    img = _canvas()
    img[40:46, 4:10] = (0, 200, 0)  # start, bottom left: centre (7, 43)
    img[4:10, 70:76] = (220, 0, 0)  # goal, top right: centre (73, 7)
    m = find_markers(img)
    assert m.start == pytest.approx((7.0, 43.0))
    assert m.goal == pytest.approx((73.0, 7.0))
    assert m.heading == pytest.approx(math.atan2(36.0, 66.0))  # up and to the right
    assert m.pixels.sum() == 72


def test_largest_blob_wins_and_specks_are_ignored():
    img = _canvas()
    img[10:12, 10:12] = (0, 255, 0)  # 4 px
    img[20:30, 20:30] = (0, 255, 0)  # 100 px
    img[0, 0] = (255, 0, 0)  # 1 px speck, below min_area
    m = find_markers(img)
    assert m.start == pytest.approx((25.0, 25.0))
    assert m.goal is None and m.heading == 0.0


def test_dark_grey_and_yellow_are_not_markers():
    img = _canvas()
    img[0:10, 0:10] = (40, 40, 40)
    img[10:20, 0:10] = (230, 230, 0)  # yellow: red and green both high
    img[20:30, 0:10] = (60, 90, 60)  # dull green, below the level
    green, red = colour_masks(img)
    assert not green.any() and not red.any()


def test_gray_and_transparent_images_have_no_markers():
    assert find_markers(np.zeros((5, 5, 1), dtype=np.uint8)).start is None
    rgba = np.zeros((6, 6, 4), dtype=np.uint8)
    rgba[:, :, 1] = 255  # green but fully transparent
    assert find_markers(rgba).start is None
    rgba[:, :, 3] = 255
    assert find_markers(rgba).start == pytest.approx((3.0, 3.0))
    with pytest.raises(ValueError):
        find_markers(np.zeros((5, 5), dtype=np.uint8))
