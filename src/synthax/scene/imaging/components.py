"""Connected-component labelling of a boolean mask (4-connectivity, no recursion).

Works on horizontal runs: runs in neighbouring rows that share a column are merged
with a union-find, so the cost grows with the number of runs, not of pixels.
"""

from __future__ import annotations

import numpy as np


def _runs(row: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
    return list(zip(edges[0::2].tolist(), edges[1::2].tolist()))


def label_components(mask: np.ndarray, min_area: int = 1) -> tuple[np.ndarray, int]:
    """Label the 4-connected True regions of ``mask``.

    Returns ``(labels, count)``: an ``int32`` array of the mask's shape with 0 for the
    background and 1 to ``count`` for the components, numbered in raster order of their
    first pixel. Components with fewer than ``min_area`` pixels are dropped (labelled 0).
    """
    m = np.asarray(mask)
    if m.ndim != 2 or m.dtype != bool:
        raise ValueError(f"expected a 2-D bool mask, got {m.dtype} {m.shape}")
    if min_area < 1:
        raise ValueError("min_area must be at least 1")
    parent: list[int] = []

    def find(i: int) -> int:
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    rows: list[list[tuple[int, int, int]]] = []  # per row: (start, end, run id)
    prev: list[tuple[int, int, int]] = []
    for y in range(m.shape[0]):
        cur = []
        k = 0
        for s, e in _runs(m[y]):
            rid = len(parent)
            parent.append(rid)
            while k < len(prev) and prev[k][1] <= s:
                k += 1
            j = k
            while j < len(prev) and prev[j][0] < e:
                a, b = find(prev[j][2]), find(rid)
                if a != b:
                    parent[max(a, b)] = min(a, b)
                j += 1
            cur.append((s, e, rid))
        rows.append(cur)
        prev = cur

    area: dict[int, int] = {}
    for cur in rows:
        for s, e, rid in cur:
            root = find(rid)
            area[root] = area.get(root, 0) + e - s
    # Roots are the smallest run id of a component, so sorting them is raster order.
    number = {}
    for root in sorted(area):
        if area[root] >= min_area:
            number[root] = len(number) + 1
    labels = np.zeros(m.shape, dtype=np.int32)
    for y, cur in enumerate(rows):
        for s, e, rid in cur:
            n = number.get(find(rid), 0)
            if n:
                labels[y, s:e] = n
    return labels, len(number)
