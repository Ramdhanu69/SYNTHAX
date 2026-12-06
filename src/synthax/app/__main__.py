"""``python -m synthax.app [--port N] [--no-window] [--fullscreen] [--no-train]``

Starts the live server on 127.0.0.1 (a free port unless ``--port`` is given) in a background
thread and shows its page in a native window: pywebview when it is installed, else a
chromeless Edge or Chrome ``--app`` window, else it prints the address. Closing the window
stops the server. With ``--no-window`` (or no window available) it serves until Ctrl+C.
The page may start training runs (the app trusts this computer); ``--no-train`` turns that off.
See docs/app.md.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Mapping
from typing import Any

from synthax.server.http_server import HOST, SimServer, serve_in_thread

TITLE = "SYNTHAX"
SIZE = (1360, 820)  # px, the window's first size
MIN_SIZE = (1000, 640)  # px, the smallest it may be resized to
PATH_BROWSERS = ("msedge", "google-chrome", "chromium")
# Standard Windows install places, below these environment folders.
WINDOWS_BROWSERS = (
    ("ProgramFiles(x86)", r"Microsoft\Edge\Application\msedge.exe"),
    ("ProgramFiles", r"Microsoft\Edge\Application\msedge.exe"),
    ("LOCALAPPDATA", r"Microsoft\Edge\Application\msedge.exe"),
    ("ProgramFiles", r"Google\Chrome\Application\chrome.exe"),
    ("ProgramFiles(x86)", r"Google\Chrome\Application\chrome.exe"),
    ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"),
)


def import_webview() -> Any | None:
    """The pywebview module, or None when it is not installed (it is optional)."""
    try:
        import webview
    except ImportError:
        return None
    return webview


def find_browser(
    env: Mapping[str, str] = os.environ,
    exists: Callable[[str], bool] = os.path.isfile,
    which: Callable[[str], str | None] = shutil.which,
) -> str | None:
    """Edge or Chrome: the standard Windows install paths first, then the PATH."""
    for var, rel in WINDOWS_BROWSERS:
        base = env.get(var)
        if base and exists(os.path.join(base, rel)):
            return os.path.join(base, rel)
    for name in PATH_BROWSERS:
        found = which(name)
        if found:
            return found
    return None


def browser_command(exe: str, url: str, profile: str, fullscreen: bool) -> list[str]:
    # Its own profile folder makes it a separate browser process, so waiting on it waits for
    # this window even when the browser is already open.
    cmd = [exe, f"--app={url}", f"--user-data-dir={profile}", f"--window-size={SIZE[0]},{SIZE[1]}",
           "--no-first-run", "--no-default-browser-check"]
    return cmd + (["--start-fullscreen"] if fullscreen else [])


def open_window(
    url: str,
    fullscreen: bool,
    webview_loader: Callable[[], Any | None] = import_webview,
    browser_finder: Callable[[], str | None] = find_browser,
    popen: Callable[..., Any] = subprocess.Popen,
) -> str | None:
    """Show ``url`` in a native window and return when it is closed: ``"pywebview"`` or
    ``"browser"``; None (at once) when neither is available."""
    webview = webview_loader()
    if webview is not None:
        webview.create_window(TITLE, url, width=SIZE[0], height=SIZE[1], min_size=MIN_SIZE, resizable=True,
                              fullscreen=fullscreen)
        webview.start()  # blocks until the window is closed
        return "pywebview"
    exe = browser_finder()
    if exe is None:
        return None
    with tempfile.TemporaryDirectory(prefix="synthax-app-", ignore_cleanup_errors=True) as profile:
        popen(browser_command(exe, url, profile, fullscreen)).wait()
    return "browser"


def wait_for_interrupt() -> None:
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


def main(
    argv: list[str] | None = None,
    window: Callable[[str, bool], str | None] = open_window,
    wait: Callable[[], None] = wait_for_interrupt,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m synthax.app")
    parser.add_argument("--port", type=int, default=0, help="TCP port on 127.0.0.1 (default: any free port)")
    parser.add_argument("--no-window", action="store_true", help="only serve; open the printed address yourself")
    parser.add_argument("--fullscreen", action="store_true", help="open the window full screen")
    parser.add_argument("--no-train", action="store_true", help="do not let the page start training runs")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be 0 to 65535")
    try:
        server = SimServer(port=args.port, scenes_dir="scenes", models_dir="models", allow_train=not args.no_train)
    except OSError as e:
        print(f"error: cannot listen on {HOST}:{args.port}: {e}", file=sys.stderr)
        return 1
    url = f"http://{HOST}:{server.port}/"
    thread = serve_in_thread(server)
    print(f"serving on {url}", flush=True)
    try:
        if args.no_window or window(url, args.fullscreen) is None:
            if not args.no_window:
                print("no window available (install pywebview, Edge or Chrome); open the address above", flush=True)
            wait()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
