"""The demo view's ES modules under /static/js/: content type, page wiring and traversal."""

import re

import pytest
from server_helpers import Live
from test_server_static import raw_get

from synthax.server.http_server import STATIC_DIR

MODULES = sorted(p.name for p in (STATIC_DIR / "js").glob("*.js"))


@pytest.fixture(scope="module")
def live():
    server = Live()
    yield server
    server.close()


@pytest.mark.parametrize("name", MODULES)
def test_modules_are_served_as_javascript(live, name):
    status, ctype, body = raw_get(live, f"/static/js/{name}")
    assert status == 200 and ctype.startswith("text/javascript")
    assert body == (STATIC_DIR / "js" / name).read_bytes()
    text = body.decode("utf-8")
    assert "http://" not in text and "https://" not in text and "//cdn" not in text
    # Modules import each other only by relative name, so they load from /static/js/.
    for spec in re.findall(r'^import .* from "([^"]+)";$', text, flags=re.M):
        assert re.fullmatch(r"\./[a-z0-9_-]+\.js", spec), spec
        assert (STATIC_DIR / "js" / spec[2:]).is_file(), spec


def test_the_page_loads_the_demo_view_as_a_module():
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert '<script type="module" src="/static/js/demoview.js"></script>' in html
    assert 'id="demo"' in html and 'id="view-kind"' in html


def test_the_exported_page_has_every_element_its_modules_look_up():
    from synthax.server.export import render_html

    trace = {"scene": "junction_1_level1", "dt": 0.1, "frames": [{"step": 0, "poses": {"ego": [0.0, 0.0, 0.0]}, "events": []}]}
    page = render_html(trace, {"name": "junction_1_level1"})
    ids = set()
    for name in ("standalone.js", "scrubber.js"):
        ids.update(re.findall(r'getElementById\("([\w-]+)"\)', (STATIC_DIR / "js" / name).read_text(encoding="utf-8")))
    ids.discard("scrub-exit")  # optional: the exported page has no live session to return to
    assert len(ids) >= 8
    for element_id in ids:
        assert f'id="{element_id}"' in page, element_id


@pytest.mark.parametrize(
    "path",
    [
        "/static/js/../http_server.py",
        "/static/js/..%2f..%2fhttp_server.py",
        "/static/js/%2e%2e/app.js",
        "/static/js/sub/demoview.js",
        "/static/js/demoview.css",
        "/static/js/missing.js",
        "/static/js/",
        "/static/js//etc/passwd",
        "/static/js/demoview.js%00",
        "/static/JS/demoview.js",
        "/static/css/style.css",
        "/static/js/Shell.js",
        "/static/js/shell.js/",
        "/static/js/shell.js%2f..%2f..%2fhttp_server.py",
        "/static/js/..%5c..%5capp%5c__main__.py",
        "/static/js/junction_frame.json",
        "/static/app/__main__.py",
    ],
)
def test_module_paths_cannot_escape(live, path):
    status, _, body = raw_get(live, path)
    assert status == 404
    assert b"import" not in body
