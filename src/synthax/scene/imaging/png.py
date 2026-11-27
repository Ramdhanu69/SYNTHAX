"""A small PNG decoder: 8-bit grayscale, RGB and RGBA, non-interlaced, all five filters.

``read_png(source)`` returns a ``uint8`` array of shape ``(height, width, channels)``
(1, 3 or 4 channels). ``source`` is a path or the file's bytes. Anything outside that
subset, a bad checksum or a truncated file raises ``PngError``.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 6: 4}  # colour type -> channels
MAX_PIXELS = 4096 * 4096


class PngError(ValueError):
    """The data is not a PNG this decoder supports."""


def _chunks(data: bytes):  # type: ignore[no-untyped-def]
    pos = len(SIGNATURE)
    while pos < len(data):
        if pos + 8 > len(data):
            raise PngError("truncated chunk header")
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        end = pos + 8 + length
        if end + 4 > len(data):
            raise PngError(f"truncated {kind!r} chunk")
        body = data[pos + 8 : end]
        (crc,) = struct.unpack(">I", data[end : end + 4])
        if zlib.crc32(kind + body) != crc:
            raise PngError(f"bad CRC in {kind!r} chunk")
        yield kind, body
        pos = end + 4


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter(raw: bytes, height: int, stride: int, bpp: int) -> np.ndarray:
    out = np.zeros((height, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.uint8)
    for y in range(height):
        start = y * (stride + 1)
        kind = raw[start]
        line = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=start + 1)
        if kind == 0:
            row = line.copy()
        elif kind == 1:  # Sub: a running sum per byte position modulo bpp
            row = np.empty(stride, dtype=np.uint8)
            for k in range(bpp):
                row[k::bpp] = np.cumsum(line[k::bpp], dtype=np.uint64) % 256
        elif kind == 2:  # Up
            row = line + prev
        elif kind in (3, 4):  # Average, Paeth: sequential
            cur = bytearray(stride)
            src, up = line.tobytes(), prev.tobytes()
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = up[i]
                if kind == 3:
                    pred = (a + b) >> 1
                else:
                    pred = _paeth(a, b, up[i - bpp] if i >= bpp else 0)
                cur[i] = (src[i] + pred) & 0xFF
            row = np.frombuffer(bytes(cur), dtype=np.uint8)
        else:
            raise PngError(f"row {y}: unknown filter type {kind}")
        out[y] = row
        prev = out[y]
    return out


def read_png(source: str | Path | bytes, max_pixels: int = MAX_PIXELS) -> np.ndarray:
    """Decode a PNG into a ``(height, width, channels)`` ``uint8`` array.

    Images with more than ``max_pixels`` pixels are refused before any decoding.
    """
    data = bytes(source) if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    if not data.startswith(SIGNATURE):
        raise PngError("not a PNG file (bad signature)")
    header = None
    idat = []
    for kind, body in _chunks(data):
        if kind == b"IHDR":
            if len(body) != 13:
                raise PngError("bad IHDR length")
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if header is None:
        raise PngError("missing IHDR chunk")
    width, height, depth, colour, compression, filter_method, interlace = header
    if depth != 8:
        raise PngError(f"bit depth {depth} is not supported (only 8)")
    if colour not in CHANNELS:
        raise PngError(f"colour type {colour} is not supported (gray 0, RGB 2, RGBA 6)")
    if compression != 0 or filter_method != 0:
        raise PngError("unknown compression or filter method")
    if interlace != 0:
        raise PngError("interlaced PNGs are not supported")
    if width == 0 or height == 0 or width * height > max_pixels:
        raise PngError(f"image size {width}x{height} is out of range")
    if not idat:
        raise PngError("missing IDAT chunk")
    channels = CHANNELS[colour]
    stride = width * channels
    expected = height * (stride + 1)
    inflater = zlib.decompressobj()
    try:
        raw = inflater.decompress(b"".join(idat), expected + 1)
    except zlib.error as e:
        raise PngError(f"bad image data ({e})") from e
    if len(raw) != expected:
        raise PngError(f"image data has {len(raw)} bytes, expected {expected}")
    return _unfilter(raw, height, stride, channels).reshape(height, width, channels)


def _chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def write_png(image: np.ndarray, path: str | Path | None = None) -> bytes:
    """Encode an image as an 8-bit PNG (filter 0 on every row) and return the bytes.

    ``image`` is ``(height, width)`` or ``(height, width, channels)`` with 1, 3 or 4
    channels, ``uint8`` or ``bool`` (True becomes 255). Writes the file too when
    ``path`` is given.
    """
    img = np.asarray(image)
    if img.dtype == bool:
        img = img.astype(np.uint8) * 255
    if img.dtype != np.uint8:
        raise PngError(f"expected a uint8 or bool image, got {img.dtype}")
    if img.ndim == 2:
        img = img[:, :, None]
    if img.ndim != 3 or img.shape[2] not in (1, 3, 4) or img.shape[0] == 0 or img.shape[1] == 0:
        raise PngError(f"expected (height, width[, 1|3|4]), got shape {img.shape}")
    height, width, channels = img.shape
    colour = {v: k for k, v in CHANNELS.items()}[channels]
    rows = np.concatenate([np.zeros((height, 1), dtype=np.uint8), img.reshape(height, -1)], axis=1)
    data = (
        SIGNATURE
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(rows.tobytes(), 9))
        + _chunk(b"IEND", b"")
    )
    if path is not None:
        Path(path).write_bytes(data)
    return data
