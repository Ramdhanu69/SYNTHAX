"""End-to-end check of the desktop app: ``python scripts/app_check.py``.

Starts ``python -m synthax.app --no-window`` on a free port, fetches the page, checks that
it has a screen for every route (#/home, #/car, #/drone, #/custom, #/train, #/journey), and
fetches every asset the routes need: the style sheet, the scripts and every ES module they
import, each with its content type. Stops the app and exits 0 when everything resolves, else 1.
"""

from __future__ import annotations

import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ("home", "car", "drone", "custom", "train", "journey")
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html"}
STOP_TIMEOUT = 30.0  # s to wait for the app to exit
_IMPORT = re.compile(r'^import \{[^}]*\} from "(\./[A-Za-z0-9_-]+\.js)";$', re.M)


def fetch(url: str) -> tuple[int, str, str]:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.headers.get("Content-Type", ""), resp.read().decode("utf-8")


def assets(base: str, page: str) -> list[str]:
    """The page's style sheets and scripts, and every module they import, as absolute paths."""
    found = re.findall(r'<link rel="stylesheet" href="(/static/[^"]+)">', page)
    todo = re.findall(r'<script(?: type="module")? src="(/static/[^"]+)"></script>', page)
    seen: set[str] = set()
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        if path.startswith("/static/js/"):
            todo.extend("/static/js/" + spec[2:] for spec in _IMPORT.findall(fetch(base + path)[2]))
    return found + sorted(seen)


def check(base: str) -> list[str]:
    status, ctype, page = fetch(base + "/")
    if status != 200 or not ctype.startswith("text/html"):
        return [f"/: {status} {ctype}"]
    problems = [f"#/{r}: the page has no screen-{r}" for r in ROUTES if f'id="screen-{r}"' not in page]
    paths = assets(base, page)
    for path in paths:
        status, ctype, _ = fetch(base + path)
        want = TYPES[Path(path).suffix]
        if status != 200 or not ctype.startswith(want):
            problems.append(f"{path}: {status} {ctype}, expected {want}")
    print(f"checked the page, {len(ROUTES)} routes and {len(paths)} assets")
    return problems


def main() -> int:
    app = subprocess.Popen([sys.executable, "-m", "synthax.app", "--no-window", "--port", "0"], cwd=ROOT,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        url = None
        for line in app.stdout:  # the app prints its address once it listens
            m = re.search(r"serving on (http://127\.0\.0\.1:\d+)/", line)
            if m:
                url = m.group(1)
                break
        if url is None:
            print("error: the app did not start", file=sys.stderr)
            return 1
        problems = check(url)
    finally:
        app.terminate()
        app.wait(STOP_TIMEOUT)
    for p in problems:
        print("error:", p, file=sys.stderr)
    if not problems:
        print("ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
