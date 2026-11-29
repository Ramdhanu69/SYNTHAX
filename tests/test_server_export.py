"""``python -m synthax.server export-html``: one self-contained HTML replay of a trace."""

import json
import re
import shutil
import subprocess

import pytest

from synthax.scene.scenarios.junction import generate_junction
from synthax.server.__main__ import main
from synthax.server.drivers import make_driver
from synthax.server.export import _json, bundle, scene_for_trace
from synthax.server.frames import scene_payload
from synthax.server.session import JunctionSpec, SimSession

NODE = shutil.which("node")


@pytest.fixture(scope="module")
def junction_trace(tmp_path_factory):
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=1), seed=3, driver=make_driver("oracle"), driver_name="oracle")
    s.step(60)
    path = tmp_path_factory.mktemp("trace") / "junction.json"
    s.trace.save(path)
    s.close()
    return path


def embedded(page, element_id):
    m = re.search(rf'<script type="application/json" id="{element_id}">(.*?)</script>', page, re.S)
    return json.loads(m.group(1))


def test_export_embeds_everything_and_loads_nothing(junction_trace, tmp_path, capsys):
    out = tmp_path / "replay.html"
    assert main(["export-html", str(junction_trace), str(out)]) == 0
    assert "wrote" in capsys.readouterr().out
    page = out.read_text(encoding="utf-8")
    assert not re.search(r"https?:", page, re.I)
    assert not re.search(r"<(script|link|img)[^>]*\b(src|href)=", page, re.I)
    assert "@import" not in page and "url(" not in page
    trace = json.loads(junction_trace.read_text(encoding="utf-8"))
    assert embedded(page, "synthax-trace") == trace
    scene = embedded(page, "synthax-scene")
    assert scene["name"] == trace["scene"] == "junction_40000_level1"
    assert scene["overlays"]["route"]
    assert "startStandalone" in page and 'id="scrub-range"' in page


def test_the_scene_comes_from_the_name_or_from_a_file(tmp_path, capsys):
    assert scene_payload(scene_for_trace({"scene": "junction_7_level2"})) == scene_payload(generate_junction(7, 2))
    trace = {"scene": "two_rooms", "dt": 0.1, "frames": [{"step": 0, "poses": {"ego": [0.0, 0.0, 0.0]}, "events": []}]}
    path = tmp_path / "t.json"
    path.write_text(json.dumps(trace), encoding="utf-8")
    assert main(["export-html", str(path), str(tmp_path / "a.html")]) == 1
    assert "--scene" in capsys.readouterr().err
    assert main(["export-html", str(path), str(tmp_path / "b.html"), "--scene", "scenes/two_rooms.json"]) == 0
    assert embedded((tmp_path / "b.html").read_text(encoding="utf-8"), "synthax-scene")["name"] == "two_rooms"
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["export-html", str(bad), str(tmp_path / "c.html")]) == 1


def test_embedded_json_cannot_close_its_script_tag():
    text = _json({"name": "</script><script>alert(1)</script>"})
    assert "<" not in text
    assert json.loads(text)["name"] == "</script><script>alert(1)</script>"


def test_the_bundle_has_every_module_once_dependencies_first():
    script = bundle()
    names = re.findall(r"^// ([a-z]+\.js)$", script, re.M)
    assert names[-1] == "standalone.js" and len(names) == len(set(names))
    assert names.index("projection.js") < names.index("drawlist.js") < names.index("compose.js")
    assert not re.search(r"^\s*(import|export)\b", script, re.M)


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_bundle_parses_and_wires_up_in_node():
    script = bundle() + "\nconsole.log(typeof __m_compose_js.drawDemo, __m_replay_js.extractMarkers({frames: []}).length);"
    run = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["function", "0"]
