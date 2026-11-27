"""Scenes uploaded to the server: scene JSON, or a PNG plan through the image importer.

The body of ``POST /api/scenes`` is one of

- ``{"scene": {...}}``: a scene in the JSON format, fully validated (``scene_from_dict``);
- ``{"png_base64": "...", "width_m": number}`` with optional ``invert`` (bool),
  ``min_gap`` (m) and ``name``: a top-down plan imported with ``scene_from_image``.

Limits: the HTTP body is at most 2 MB, an image at most ``MAX_PIXELS`` pixels, a scene at
most ``MAX_BODIES`` obstacles plus actors (each becomes a physics body).
"""

from __future__ import annotations

import base64
import binascii
import math
from typing import Any

from synthax.scene import Scene, SceneError, scene_from_dict
from synthax.scene.imaging.fromimage import scene_from_image
from synthax.scene.imaging.png import PngError, read_png

MAX_PIXELS = 1024 * 1024
MAX_BODIES = 2000
MAX_NAME = 100


class UploadError(ValueError):
    """An upload that is malformed, too large or not a valid scene."""


def _check_size(scene: Scene) -> Scene:
    n = len(scene.obstacles) + len(scene.actors)
    if n > MAX_BODIES:
        raise UploadError(f"scene: {n} obstacles and actors, at most {MAX_BODIES} (try min_gap or a cleaner image)")
    return scene


def scene_from_upload(body: Any) -> Scene:
    if not isinstance(body, dict):
        raise UploadError("body: expected a JSON object")
    if "scene" in body:
        if set(body) != {"scene"}:
            raise UploadError(f"{sorted(set(body) - {'scene'})[0]}: unknown key next to scene")
        try:
            return _check_size(scene_from_dict(body["scene"]))
        except SceneError as e:
            raise UploadError(f"scene: {e}") from e
    if "png_base64" not in body:
        raise UploadError("body: expected a scene or png_base64")
    unknown = sorted(set(body) - {"png_base64", "width_m", "invert", "min_gap", "name"})
    if unknown:
        raise UploadError(f"{unknown[0]}: unknown key")
    if "width_m" not in body:
        raise UploadError("width_m: required with png_base64")
    width = body["width_m"]
    if isinstance(width, bool) or not isinstance(width, (int, float)) or not math.isfinite(width) or not 0 < width <= 1000:
        raise UploadError("width_m: expected a number above 0 and at most 1000")
    invert = body.get("invert", False)
    if not isinstance(invert, bool):
        raise UploadError("invert: expected true or false")
    min_gap = body.get("min_gap")
    if min_gap is not None and (isinstance(min_gap, bool) or not isinstance(min_gap, (int, float))):
        raise UploadError("min_gap: expected a number or null")
    name = body.get("name", "upload")
    if not isinstance(name, str) or len(name) > MAX_NAME:
        raise UploadError(f"name: expected a string of at most {MAX_NAME} characters")
    if not isinstance(body["png_base64"], str):
        raise UploadError("png_base64: expected a base64 string")
    try:
        data = base64.b64decode(body["png_base64"], validate=True)
    except (binascii.Error, ValueError) as e:
        raise UploadError(f"png_base64: not valid base64 ({e})") from e
    try:
        image = read_png(data, max_pixels=MAX_PIXELS)
        scene = scene_from_image(image, float(width), name=name, dark_is_obstacle=not invert, min_gap=min_gap)
    except (PngError, SceneError) as e:
        raise UploadError(f"png_base64: {e}") from e
    return _check_size(scene)
