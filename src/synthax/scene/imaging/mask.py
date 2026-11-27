"""Gray conversion and an Otsu threshold: an image becomes a boolean obstacle mask."""

from __future__ import annotations

import numpy as np


def to_gray(image: np.ndarray) -> np.ndarray:
    """``uint8`` gray ``(height, width)`` from a 1, 3 or 4 channel ``uint8`` image.

    RGB uses the ITU-R BT.601 luma weights. Alpha is composited on white, so a
    transparent pixel counts as empty floor.
    """
    img = np.asarray(image)
    if img.ndim == 2:
        img = img[:, :, None]
    if img.ndim != 3 or img.shape[2] not in (1, 3, 4) or img.dtype != np.uint8:
        raise ValueError(f"expected a uint8 image with 1, 3 or 4 channels, got {img.dtype} {img.shape}")
    x = img.astype(np.float64)
    if img.shape[2] == 1:
        gray = x[:, :, 0]
    else:
        gray = x[:, :, 0] * 0.299 + x[:, :, 1] * 0.587 + x[:, :, 2] * 0.114
        if img.shape[2] == 4:
            alpha = x[:, :, 3] / 255.0
            gray = gray * alpha + 255.0 * (1.0 - alpha)
    return np.clip(np.rint(gray), 0, 255).astype(np.uint8)


def otsu_threshold(gray: np.ndarray) -> int:
    """The level ``t`` maximizing the between-class variance of ``<= t`` and ``> t``.

    A single-valued image has no split; it gets the mid level 127.
    """
    hist = np.bincount(np.asarray(gray, dtype=np.uint8).ravel(), minlength=256).astype(np.float64)
    if np.count_nonzero(hist) < 2:
        return 127
    levels = np.arange(256, dtype=np.float64)
    w0 = np.cumsum(hist)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * levels)
    mean_total = m0[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        mu0 = m0 / w0
        mu1 = (mean_total - m0) / w1
        between = w0 * w1 * (mu0 - mu1) ** 2
    between[~np.isfinite(between)] = -1.0
    return int(np.argmax(between))


def obstacle_mask(image: np.ndarray, dark_is_obstacle: bool = True, threshold: int | None = None) -> np.ndarray:
    """Boolean ``(height, width)`` mask, True where the image shows an obstacle.

    Pixels at or below the threshold (Otsu's when ``threshold`` is None) are dark.
    With ``dark_is_obstacle`` false, the light pixels are the obstacles instead.
    """
    gray = to_gray(image)
    t = otsu_threshold(gray) if threshold is None else int(threshold)
    if not 0 <= t <= 255:
        raise ValueError(f"threshold must be 0 to 255, got {threshold}")
    dark = gray <= t
    return dark if dark_is_obstacle else ~dark
