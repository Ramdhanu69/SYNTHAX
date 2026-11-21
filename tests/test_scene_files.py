"""The example scenes in scenes/ validate, match their golden hashes and have a route."""

import json
from pathlib import Path

import pytest

from synthax.engine import generate_level
from synthax.scene import load_scene, scene_hash, scene_to_bytes
from synthax.scene.convert import level_to_scene
from synthax.scene.raster import plan_route

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = json.loads((Path(__file__).parent / "scene_hashes.json").read_text())
FILES = sorted((ROOT / "scenes").glob("*.json"))


def test_every_scene_has_a_golden_hash():
    assert [f.name for f in FILES] == sorted(GOLDEN)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_scene_file(path):
    scene = load_scene(path)
    assert scene_hash(scene) == GOLDEN[path.name]
    assert path.read_bytes() == scene_to_bytes(scene)  # stored in canonical form
    assert plan_route(scene, scene.ego.pose[:2], scene.ego.goal.position) is not None


def test_level_seed_7_is_the_converted_level():
    assert load_scene(ROOT / "scenes" / "level_seed_7.json") == level_to_scene(generate_level(7))
