import numpy as np
import pytest

from synthax.scene.imaging.mask import obstacle_mask, otsu_threshold, to_gray
from synthax.scene.imaging.png import PngError, read_png, write_png


def test_all_black_image_png_and_otsu():
    black = np.zeros((8, 8, 3), dtype=np.uint8)
    decoded = read_png(write_png(black))
    assert decoded.shape == (8, 8, 3)
    assert np.array_equal(decoded, black)

    gray = to_gray(decoded)
    assert otsu_threshold(gray) == 127
    assert np.all(obstacle_mask(decoded, dark_is_obstacle=True))
    assert not np.any(obstacle_mask(decoded, dark_is_obstacle=False))


def test_all_white_image_png_and_otsu():
    white = np.full((8, 8, 3), 255, dtype=np.uint8)
    decoded = read_png(write_png(white))
    assert decoded.shape == (8, 8, 3)
    assert np.array_equal(decoded, white)

    gray = to_gray(decoded)
    assert otsu_threshold(gray) == 127
    assert not np.any(obstacle_mask(decoded, dark_is_obstacle=True))
    assert np.all(obstacle_mask(decoded, dark_is_obstacle=False))


@pytest.mark.parametrize("channels", [1, 3, 4])
def test_one_by_one_image_png_and_otsu(channels: int):
    img = np.full((1, 1, channels), 42, dtype=np.uint8)
    if channels == 4:
        img[0, 0, 3] = 255
    decoded = read_png(write_png(img))
    assert decoded.shape == (1, 1, channels)
    assert np.array_equal(decoded, img)

    gray = to_gray(decoded)
    assert gray.shape == (1, 1)
    assert otsu_threshold(gray) == 127
    mask = obstacle_mask(decoded)
    assert mask.shape == (1, 1)
    assert mask.dtype == bool
    assert bool(mask[0, 0]) is True


def test_truncated_png_raises_clear_error(tmp_path):
    raw = write_png(np.zeros((4, 4, 3), dtype=np.uint8))

    for cut in (0, 4, 12, 24, len(raw) - 5):
        bad_path = tmp_path / f"trunc_{cut}.png"
        bad_path.write_bytes(raw[:cut])
        with pytest.raises(PngError) as exc_info:
            read_png(bad_path)
        assert str(exc_info.value)
