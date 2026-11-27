"""Find a green start blob and a red goal blob in an RGB(A) plan image.

A pixel is green when G >= 100 and G exceeds both R and B by at least 60; red is the
same with R. The largest 4-connected blob of each colour (at least ``min_area`` pixels)
is the marker; its centroid is the position. Positions are in pixels, ``x`` along the
columns and ``y`` along the rows, pixel centres at ``+0.5``. The start heading points at
the goal in a y-up frame (rows grow downward, so the row difference is negated), or is 0
without a goal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .components import label_components

MIN_LEVEL = 100
MARGIN = 60


@dataclass(frozen=True)
class Markers:
    start: tuple[float, float] | None
    goal: tuple[float, float] | None
    heading: float
    pixels: np.ndarray  # bool (height, width): every green or red pixel, blob or not


def colour_masks(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``(green, red)`` boolean masks. Gray images have neither; transparent pixels count as neither."""
    img = np.asarray(image)
    if img.ndim != 3 or img.dtype != np.uint8 or img.shape[2] not in (1, 3, 4):
        raise ValueError(f"expected a uint8 image with 1, 3 or 4 channels, got {img.dtype} {img.shape}")
    if img.shape[2] == 1:
        none = np.zeros(img.shape[:2], dtype=bool)
        return none, none.copy()
    r, g, b = (img[:, :, i].astype(np.int16) for i in range(3))
    opaque = img[:, :, 3] >= 128 if img.shape[2] == 4 else True
    green = (g >= MIN_LEVEL) & (g - r >= MARGIN) & (g - b >= MARGIN) & opaque
    red = (r >= MIN_LEVEL) & (r - g >= MARGIN) & (r - b >= MARGIN) & opaque
    return green, red


def _blob_centroid(mask: np.ndarray, min_area: int) -> tuple[float, float] | None:
    labels, n = label_components(mask, min_area=min_area)
    if n == 0:
        return None
    sizes = np.bincount(labels.ravel(), minlength=n + 1)[1:]
    rows, cols = np.nonzero(labels == int(np.argmax(sizes)) + 1)
    return float(cols.mean()) + 0.5, float(rows.mean()) + 0.5


def find_markers(image: np.ndarray, min_area: int = 4) -> Markers:
    green, red = colour_masks(image)
    start = _blob_centroid(green, min_area)
    goal = _blob_centroid(red, min_area)
    heading = 0.0
    if start is not None and goal is not None:
        heading = math.atan2(-(goal[1] - start[1]), goal[0] - start[0])
    return Markers(start=start, goal=goal, heading=heading, pixels=green | red)
