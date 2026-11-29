"""``python -m synthax.server export-html TRACE.json OUT.html [--scene SCENE.json]``.

Writes one self-contained HTML file that replays a trace in the demo view: the client
modules bundled into one inline script, the stylesheet inline, the trace and the scene
payload embedded as JSON. It loads nothing over the network and opens from disk.

The scene is ``--scene`` if given; otherwise a generated junction is rebuilt from the
trace's scene name (``junction_<seed>_level<n>``).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from typing import Any

from synthax.scene import load_scene
from synthax.scene.scenarios.junction import generate_junction
from synthax.scene.schema import Scene
from synthax.sim.trace import load_trace

from .frames import scene_payload
from .http_server import STATIC_DIR

JS_DIR = STATIC_DIR / "js"
ENTRY = "standalone.js"
_IMPORT = re.compile(r'^import \{([^}]*)\} from "\./([A-Za-z0-9_-]+\.js)";\n', re.M)
_JUNCTION = re.compile(r"^junction_(\d+)_level([0-3])$")


def _var(name: str) -> str:
    return "__m_" + re.sub(r"\W", "_", name)


def bundle(js_dir: Path = JS_DIR, entry: str = ENTRY) -> str:
    """The entry module and everything it imports as one classic script: each module runs in
    its own function scope (dependencies first) and returns the names other modules import."""
    sources: dict[str, str] = {}
    imports: dict[str, list[tuple[list[str], str]]] = {}
    order: list[str] = []

    def visit(name: str, stack: tuple[str, ...]) -> None:
        if name in stack:
            raise ValueError(f"import cycle: {' -> '.join(stack + (name,))}")
        if name in sources:
            return
        text = (js_dir / name).read_text(encoding="utf-8")
        sources[name] = text
        imports[name] = [([n.strip() for n in names.split(",") if n.strip()], dep) for names, dep in _IMPORT.findall(text)]
        for _, dep in imports[name]:
            visit(dep, stack + (name,))
        order.append(name)

    visit(entry, ())
    wanted: dict[str, set[str]] = {name: set() for name in order}
    for name in order:
        for names, dep in imports[name]:
            wanted[dep].update(names)
    parts = []
    for name in order:
        body = re.sub(r"^export (?=(async )?function |const |let |class )", "", _IMPORT.sub("", sources[name]), flags=re.M)
        if re.search(r"^\s*(import|export)\b", body, re.M):
            raise ValueError(f"{name}: only single-line named imports and exported declarations can be bundled")
        head = "".join(f"const {{ {', '.join(names)} }} = {_var(dep)};\n" for names, dep in imports[name])
        tail = f"return {{ {', '.join(sorted(wanted[name]))} }};\n"
        parts.append(f"// {name}\nconst {_var(name)} = (() => {{\n{head}{body}{tail}}})();\n")
    return "".join(parts)


def _json(value: Any) -> str:
    # "<" only occurs inside JSON strings, where < means the same; no "</script" can close the tag.
    return json.dumps(value, separators=(",", ":")).replace("<", "\\u003c")


def scene_for_trace(trace: dict[str, Any], scene_path: str | Path | None = None) -> Scene:
    if scene_path is not None:
        return load_scene(scene_path)
    m = _JUNCTION.match(str(trace["scene"]))
    if not m:
        raise ValueError(f"trace of scene {trace['scene']!r}: pass its scene file with --scene")
    return generate_junction(int(m.group(1)), int(m.group(2)))


def render_html(trace: dict[str, Any], payload: dict[str, Any]) -> str:
    script = bundle()
    lowered = script.lower()
    if "</script" in lowered or "<!--" in lowered:
        raise ValueError("a client module contains text that would end the inline script")
    css = (STATIC_DIR / "style.css").read_text(encoding="utf-8")
    title = html.escape(f"Synthax replay: {trace['scene']}")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
{css}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <span class="hint">Space play/pause, arrows step and speed, R restart, V camera</span>
</header>
<main>
  <section id="stage">
    <canvas id="demo" aria-label="Chase view of the replayed episode"></canvas>
    <div id="scrub" hidden>
      <button id="scrub-play" type="button">Pause</button>
      <div id="scrub-track">
        <input id="scrub-range" type="range" min="0" max="0" step="1" value="0" aria-label="Replay position">
        <div id="scrub-marks"></div>
      </div>
      <output id="scrub-step"></output>
    </div>
  </section>
</main>
<script type="application/json" id="synthax-scene">{_json(payload)}</script>
<script type="application/json" id="synthax-trace">{_json(trace)}</script>
<script>
"use strict";
{script}</script>
</body>
</html>
"""


def export_html(trace_path: str | Path, out_path: str | Path, scene_path: str | Path | None = None) -> Path:
    trace = load_trace(trace_path)
    if not trace["frames"]:
        raise ValueError(f"{trace_path}: the trace has no frames")
    out = Path(out_path)
    out.write_text(render_html(trace, scene_payload(scene_for_trace(trace, scene_path))), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m synthax.server export-html")
    parser.add_argument("trace", help="trace file (JSON) to replay")
    parser.add_argument("out", help="HTML file to write")
    parser.add_argument("--scene", default=None, help="scene file of the trace (default: rebuild a generated junction)")
    args = parser.parse_args(argv)
    try:
        out = export_html(args.trace, args.out, args.scene)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0
