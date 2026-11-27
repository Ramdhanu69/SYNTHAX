"""``synthax.scene.imaging.components.label_components``."""

import time

import numpy as np
import pytest

from synthax.scene.imaging.components import label_components


def _flood_count(mask):
    """Reference: count 4-connected components with an explicit stack."""
    seen = np.zeros_like(mask)
    count = 0
    for y, x in zip(*np.nonzero(mask)):
        if seen[y, x]:
            continue
        count += 1
        stack = [(y, x)]
        seen[y, x] = True
        while stack:
            cy, cx = stack.pop()
            for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if 0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1] and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
    return count


def test_four_connectivity_and_raster_numbering():
    m = np.array(
        [
            [1, 1, 0, 0, 1],
            [0, 1, 0, 1, 1],
            [0, 0, 1, 0, 0],  # diagonal only: a separate component
            [1, 0, 0, 0, 1],
        ],
        dtype=bool,
    )
    labels, n = label_components(m)
    assert n == 5
    assert labels[0, 0] == labels[1, 1] == 1
    assert labels[0, 4] == labels[1, 3] == 2
    assert labels[2, 2] == 3 and labels[3, 0] == 4 and labels[3, 4] == 5
    assert (labels > 0).tolist() == m.tolist()


def test_u_shape_merges_late():
    m = np.zeros((6, 7), dtype=bool)
    m[0:5, 1] = m[0:5, 5] = True
    m[4, 1:6] = True
    labels, n = label_components(m)
    assert n == 1 and set(np.unique(labels)) == {0, 1}


def test_min_area_drops_small_components():
    m = np.zeros((10, 10), dtype=bool)
    m[0, 0] = True
    m[5:8, 5:8] = True
    labels, n = label_components(m, min_area=4)
    assert n == 1 and labels[0, 0] == 0 and (labels[5:8, 5:8] == 1).all()
    with pytest.raises(ValueError):
        label_components(m, min_area=0)
    with pytest.raises(ValueError):
        label_components(m.astype(int))


def test_matches_a_flood_fill_on_random_masks():
    rng = np.random.default_rng(3)
    for p in (0.3, 0.5, 0.6):
        m = rng.random((40, 50)) < p
        labels, n = label_components(m)
        assert n == _flood_count(m)
        assert ((labels > 0) == m).all()


def test_500_by_500_under_a_second():
    rng = np.random.default_rng(1)
    m = rng.random((500, 500)) < 0.5
    t = time.perf_counter()
    labels, n = label_components(m)
    assert time.perf_counter() - t < 1.0
    assert n > 0 and ((labels > 0) == m).all()
