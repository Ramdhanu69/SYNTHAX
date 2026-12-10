"""The browser client's static files: content types, headers and path traversal."""

import http.client
from xml.etree import ElementTree

import pytest
from server_helpers import Live

from synthax.server.http_server import STATIC_DIR


@pytest.fixture(scope="module")
def live():
    server = Live()
    yield server
    server.close()


def raw_get(live, path):
    """GET a path exactly as written (urllib would normalize some of these)."""
    conn = http.client.HTTPConnection("127.0.0.1", live.server.port, timeout=10)
    conn.putrequest("GET", path, skip_host=True)
    conn.putheader("Host", f"127.0.0.1:{live.server.port}")
    conn.endheaders()
    resp = conn.getresponse()
    out = resp.status, resp.getheader("Content-Type"), resp.read()
    conn.close()
    return out


@pytest.mark.parametrize(
    "path, name, ctype",
    [
        ("/", "index.html", "text/html"),
        ("/index.html", "index.html", "text/html"),
        ("/static/index.html", "index.html", "text/html"),
        ("/static/app.js", "app.js", "text/javascript"),
        ("/static/style.css", "style.css", "text/css"),
        ("/static/js/editor.js", "js/editor.js", "text/javascript"),
        ("/static/js/editorview.js", "js/editorview.js", "text/javascript"),
        ("/static/js/presets.js", "js/presets.js", "text/javascript"),
    ],
)
def test_files_are_served_with_their_types(live, path, name, ctype):
    status, content_type, body = raw_get(live, path)
    assert status == 200 and content_type.startswith(ctype)
    assert body == (STATIC_DIR / name).read_bytes()


def test_the_favicon_is_a_small_svg_and_the_page_links_to_it(live):
    status, content_type, body = raw_get(live, "/favicon.ico")
    assert status == 200 and content_type == "image/svg+xml"
    assert ElementTree.fromstring(body).tag == "{http://www.w3.org/2000/svg}svg" and len(body) < 1024
    assert '<link rel="icon" href="/favicon.ico" type="image/svg+xml">' in (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert live.request("POST", "/favicon.ico", {})[0] == 405


def test_html_has_a_strict_policy_and_no_external_resources(live):
    status, headers, body = live.request("GET", "/")
    assert status == 200
    assert "default-src 'none'" in headers["Content-Security-Policy"]
    for name in ("index.html", "app.js", "style.css"):
        text = (STATIC_DIR / name).read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text and "//cdn" not in text


@pytest.mark.parametrize(
    "path",
    [
        "/static/../http_server.py",
        "/static/..%2fhttp_server.py",
        "/static/..%2F..%2Fpyproject.toml",
        "/static/%2e%2e/http_server.py",
        "/static/..%5chttp_server.py",
        "/static//etc/passwd",
        "/static/%2Fetc%2Fpasswd",
        "/static/C:%5CWindows%5Cwin.ini",
        "/static/C:/Windows/win.ini",
        "/static/",
        "/static/missing.js",
        "/static/app.js%00.css",
        "/static/index.html%0a",
        "/../pyproject.toml",
        "/static/__init__.py",
        "/static/js/../../custom_maps.py",
        "/static/js/..%2f..%2fcustom_maps.py",
        "/static/js/editor.js/../../../scene/custom.py",
    ],
)
def test_traversal_and_unknown_files_are_refused(live, path):
    status, _, body = raw_get(live, path)
    assert status == 404
    assert b"import" not in body and b"[project]" not in body


def test_only_get(live):
    assert live.call("POST", "/static/app.js", {})[0] == 405
    assert live.call("DELETE", "/")[0] == 405
