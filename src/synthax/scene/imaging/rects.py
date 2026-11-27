"""Cover a mask with non-overlapping axis-aligned rectangles (greedy maximal rectangles).

A rectangle is ``(row0, col0, row1, col1)`` in pixels, end exclusive. The cover is
exact: the union of the rectangles is the mask and no two of them overlap.
"""

from __future__ import annotations

import numpy as np

Rect = tuple[int, int, int, int]


def _first_false(flags: np.ndarray) -> int:
    off = np.flatnonzero(~flags)
    return int(off[0]) if off.size else int(flags.size)


def rectangles(mask: np.ndarray) -> list[Rect]:
    """Greedy cover of a boolean mask, in raster order of the rectangles' top-left pixels.

    From the first uncovered pixel, two candidates are grown: right then down, and down
    then right. The larger one is kept (ties: right then down). Each candidate is
    maximal: it cannot grow right or down without covering an empty pixel.
    """
    rem = np.array(mask, dtype=bool, copy=True)
    if rem.ndim != 2:
        raise ValueError(f"expected a 2-D mask, got shape {rem.shape}")
    out: list[Rect] = []
    height = rem.shape[0]
    for r in range(height):
        while True:
            cols = np.flatnonzero(rem[r])
            if cols.size == 0:
                break
            c = int(cols[0])
            # right, then down
            e1 = c + _first_false(rem[r, c:])
            b1 = r + _first_false(rem[r:, c:e1].all(axis=1))
            # down, then right
            b2 = r + _first_false(rem[r:, c])
            e2 = c + _first_false(rem[r:b2, c:].all(axis=0))
            if (b2 - r) * (e2 - c) > (b1 - r) * (e1 - c):
                rect = (r, c, b2, e2)
            else:
                rect = (r, c, b1, e1)
            rem[rect[0] : rect[2], rect[1] : rect[3]] = False
            out.append(rect)
    return out


def component_rectangles(labels: np.ndarray, count: int) -> list[list[Rect]]:
    """``rectangles`` of each labelled component ``1..count``, in label order."""
    out = []
    for k in range(1, count + 1):
        rows, cols = np.nonzero(labels == k)
        if rows.size == 0:
            out.append([])
            continue
        r0, c0 = int(rows.min()), int(cols.min())
        crop = labels[r0 : int(rows.max()) + 1, c0 : int(cols.max()) + 1] == k
        out.append([(a + r0, b + c0, c + r0, d + c0) for a, b, c, d in rectangles(crop)])
    return out
