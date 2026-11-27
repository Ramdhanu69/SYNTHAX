"""``synthax.scene.imaging.png.read_png`` against PNGs built by a tiny encoder here."""

import struct
import zlib

import numpy as np
import pytest

from synthax.scene.imaging.png import PngError, read_png

COLOUR = {1: 0, 3: 2, 4: 6}


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _filter_row(kind, row, prev, bpp):
    out = bytearray()
    for i, x in enumerate(row):
        a = row[i - bpp] if i >= bpp else 0
        b = prev[i]
        c = prev[i - bpp] if i >= bpp else 0
        pred = [0, a, b, (a + b) >> 1, _paeth(a, b, c)][kind]
        out.append((x - pred) & 0xFF)
    return bytes([kind]) + bytes(out)


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def encode(img, filters=(0,), interlace=0, depth=8):
    h, w, ch = img.shape
    bpp = ch
    raw = b""
    prev = bytes(w * ch)
    for y in range(h):
        row = img[y].astype(np.uint8).tobytes()
        raw += _filter_row(filters[y % len(filters)], row, prev, bpp)
        prev = row
    ihdr = struct.pack(">IIBBBBB", w, h, depth, COLOUR[ch], 0, 0, interlace)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def _image(h, w, ch, seed=0):
    return np.random.default_rng(seed).integers(0, 256, size=(h, w, ch), dtype=np.uint8)


@pytest.mark.parametrize("kind", [0, 1, 2, 3, 4])
@pytest.mark.parametrize("ch", [1, 3, 4])
def test_every_filter_and_colour_type(kind, ch):
    img = _image(7, 9, ch, seed=kind * 10 + ch)
    out = read_png(encode(img, filters=(kind,)))
    assert out.dtype == np.uint8 and out.shape == img.shape
    assert np.array_equal(out, img)


def test_mixed_filters_per_row_and_from_a_file(tmp_path):
    img = _image(20, 13, 3, seed=5)
    path = tmp_path / "x.png"
    path.write_bytes(encode(img, filters=(0, 1, 2, 3, 4)))
    assert np.array_equal(read_png(path), img)
    assert np.array_equal(read_png(str(path)), img)


def test_rejects_bad_input():
    img = _image(4, 4, 3)
    good = encode(img)
    with pytest.raises(PngError, match="signature"):
        read_png(b"GIF89a" + good[6:])
    with pytest.raises(PngError, match="CRC"):
        read_png(good[:20] + bytes([good[20] ^ 1]) + good[21:])
    with pytest.raises(PngError, match="truncated"):
        read_png(good[:-6])
    with pytest.raises(PngError, match="interlaced"):
        read_png(encode(img, interlace=1))
    with pytest.raises(PngError, match="bit depth"):
        read_png(encode(img, depth=16))
    with pytest.raises(PngError, match="filter type"):
        h = struct.pack(">IIBBBBB", 4, 1, 8, 2, 0, 0, 0)
        read_png(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", h) + _chunk(b"IDAT", zlib.compress(b"\x07" + bytes(12))) + _chunk(b"IEND", b""))
    with pytest.raises(PngError, match="expected"):
        h = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
        read_png(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", h) + _chunk(b"IDAT", zlib.compress(b"\x00" * 5)) + _chunk(b"IEND", b""))


def test_large_image_with_paeth_is_quick():
    import time

    img = _image(200, 200, 3, seed=9)
    data = encode(img, filters=(4, 3, 1, 2))
    t = time.perf_counter()
    assert np.array_equal(read_png(data), img)
    assert time.perf_counter() - t < 10.0


@pytest.mark.parametrize("ch", [1, 3, 4])
def test_write_png_round_trip(tmp_path, ch):
    from synthax.scene.imaging.png import write_png

    img = _image(11, 17, ch, seed=ch)
    path = tmp_path / "r.png"
    data = write_png(img, path)
    assert path.read_bytes() == data
    assert np.array_equal(read_png(data), img)


def test_write_png_accepts_2d_and_bool_and_rejects_bad_shapes():
    from synthax.scene.imaging.png import write_png

    mask = np.zeros((5, 6), dtype=bool)
    mask[1:3, 2:5] = True
    out = read_png(write_png(mask))
    assert out.shape == (5, 6, 1)
    assert np.array_equal(out[:, :, 0] == 255, mask)
    with pytest.raises(PngError, match="shape"):
        write_png(np.zeros((4, 4, 2), dtype=np.uint8))
    with pytest.raises(PngError, match="uint8"):
        write_png(np.zeros((4, 4), dtype=np.float64))
