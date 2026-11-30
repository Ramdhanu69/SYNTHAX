import xml.etree.ElementTree as ET
from pathlib import Path

from synthax.scene import (
    ActorSpec,
    Behavior,
    Bounds,
    EgoSpec,
    Goal,
    Obstacle,
    PathSpec,
    Scene,
    VehicleSpec,
    load_scene,
)
from synthax.scene.svg_export import SVG_NS, export_svg, scene_to_svg


def _sample_scene() -> Scene:
    return Scene(
        name="svg_test",
        bounds=Bounds(min=(-4.0, -3.0), max=(4.0, 3.0), walls=True),
        obstacles=(
            Obstacle(id="b1", shape="box", center=(-1.0, 0.5), half_extents=(0.4, 0.5), yaw=0.3),
            Obstacle(id="c1", shape="cylinder", center=(1.5, -0.5), radius=0.35),
        ),
        ego=EgoSpec(
            vehicle=VehicleSpec(type="diffdrive"),
            pose=(-3.0, 0.0, 0.0),
            goal=Goal(position=(3.0, 0.0), radius=0.4),
        ),
        actors=(
            ActorSpec(
                id="a1",
                vehicle=VehicleSpec(type="diffdrive"),
                pose=(0.0, -1.5, 1.57),
                behavior=Behavior(type="stationary"),
            ),
        ),
        paths=(
            PathSpec(id="p1", kind="lane", points=((-3.0, 0.0), (3.0, 0.0)), width=1.0),
        ),
    )


def test_svg_parses_as_xml_and_has_one_shape_per_object(tmp_path: Path):
    scene = _sample_scene()
    out = export_svg(scene, tmp_path / "scene.svg")
    text = out.read_text(encoding="utf-8")

    # Standalone: no external href/xlink/http references other than the SVG xmlns.
    assert "http://" not in text.replace(SVG_NS, "")
    assert "https://" not in text

    root = ET.fromstring(text)
    assert root.tag == f"{{{SVG_NS}}}svg"

    obstacles = [el for el in root if el.attrib.get("data-kind") == "obstacle"]
    actors = [el for el in root if el.attrib.get("data-kind") == "actor"]
    paths = [el for el in root if el.attrib.get("data-kind") == "path"]
    egos = [el for el in root if el.attrib.get("data-kind") == "ego"]
    goals = [el for el in root if el.attrib.get("data-kind") == "goal"]

    assert len(obstacles) == len(scene.static_obstacles())
    assert len(actors) == len(scene.actors)
    assert len(paths) == len(scene.paths)
    assert len(egos) == 1
    assert len(goals) == 1


def test_svg_export_on_repo_scenes():
    for path in sorted(Path("scenes").glob("*.json")):
        scene = load_scene(path)
        root = ET.fromstring(scene_to_svg(scene))
        obstacles = [el for el in root if el.attrib.get("data-kind") == "obstacle"]
        assert len(obstacles) == len(scene.static_obstacles())
