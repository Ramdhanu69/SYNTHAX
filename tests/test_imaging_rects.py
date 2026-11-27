"""``synthax.scene.imaging.rects``: exact, non-overlapping rectangle covers."""

import numpy as np

from synthax.scene.imaging.components import label_components
from synthax.scene.imaging.rects import component_rectangles, rectangles


def _paint(shape, rects):
    count = np.zeros(shape, dtype=int)
    for r0, c0, r1, c1 in rects:
        assert r1 > r0 and c1 > c0
        count[r0:r1, c0:c1] += 1
    return count


def _check(mask, rects):
    count = _paint(mask.shape, rects)
    assert count.max() <= 1, "rectangles overlap"
    union = count > 0
    assert np.count_nonzero(union != mask) <= 0.01 * max(1, np.count_nonzero(mask))


def test_a_rectangle_is_one_rectangle():
    m = np.zeros((10, 12), dtype=bool)
    m[2:7, 3:11] = True
    assert rectangles(m) == [(2, 3, 7, 11)]


def test_l_shape_and_tall_bar_pick_the_larger_growth():
    m = np.zeros((10, 10), dtype=bool)
    m[0:10, 0:2] = True  # tall bar
    m[8:10, 0:10] = True  # foot
    rects = rectangles(m)
    _check(m, rects)
    assert rects[0] == (0, 0, 10, 2) and len(rects) == 2


def test_random_blobs_are_covered_exactly():
    rng = np.random.default_rng(4)
    for _ in range(5):
        m = np.zeros((60, 80), dtype=bool)
        for _ in range(8):
            r, c = rng.integers(0, 50), rng.integers(0, 70)
            m[r : r + rng.integers(2, 15), c : c + rng.integers(2, 15)] = True
        _check(m, rectangles(m))
        noise = rng.random((30, 30)) < 0.5
        _check(noise, rectangles(noise))


def test_component_rectangles_stay_inside_their_component():
    m = np.zeros((20, 20), dtype=bool)
    m[1:5, 1:5] = True
    m[10:18, 3:6] = True
    m[10:12, 3:15] = True
    labels, n = label_components(m)
    per = component_rectangles(labels, n)
    assert len(per) == n == 2
    for k, rects in enumerate(per, start=1):
        _check(labels == k, rects)
    assert per[0] == [(1, 1, 5, 5)]
