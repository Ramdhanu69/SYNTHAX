"""The desktop app launcher (python -m synthax.app) with fake windows and browsers."""

import socket
import urllib.error
import urllib.request

import pytest

from synthax.app.__main__ import MIN_SIZE, SIZE, TITLE, browser_command, find_browser, main, open_window


def fetch(url):
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.read()


def refused(url):
    try:
        fetch(url)
    except OSError:
        return True
    return False


class FakeWebview:
    """Records the window it is asked for; `start` loads the page, as the real one would."""

    def __init__(self):
        self.window = None
        self.page = None

    def create_window(self, title, url, **kwargs):
        self.window = (title, url, kwargs)

    def start(self):
        self.page = fetch(self.window[1])


class FakeProcess:
    def __init__(self, cmd, log):
        log.append(cmd)
        self.cmd = cmd

    def wait(self):
        status, _ = fetch(self.cmd[1].removeprefix("--app="))
        return 0 if status == 200 else 1


def test_pywebview_window_when_installed():
    fake, used = FakeWebview(), []

    def window(url, fullscreen):
        used.append(url)
        return open_window(url, fullscreen, webview_loader=lambda: fake, browser_finder=lambda: pytest.fail("no browser"))

    assert main(["--port", "0"], window=window) == 0
    title, url, kw = fake.window
    assert title == TITLE == "SYNTHAX" and url == used[0] and url.startswith("http://127.0.0.1:")
    assert kw == {"width": SIZE[0], "height": SIZE[1], "min_size": MIN_SIZE, "resizable": True, "fullscreen": False}
    assert SIZE == (1360, 820) and MIN_SIZE == (1000, 640)
    assert fake.page[0] == 200 and b"<html" in fake.page[1]
    assert refused(url), "closing the window stops the server"


def test_the_page_may_train_unless_no_train():
    seen = []

    def window(url, fullscreen):
        try:
            seen.append(fetch(url + "api/train/status")[0])
        except urllib.error.HTTPError as e:
            seen.append(e.code)
        return "pywebview"

    assert main(["--port", "0"], window=window) == 0
    assert main(["--port", "0", "--no-train"], window=window) == 0
    assert seen == [200, 403]


def test_chromeless_browser_when_pywebview_is_missing():
    log = []

    def window(url, fullscreen):
        return open_window(url, fullscreen, webview_loader=lambda: None, browser_finder=lambda: r"C:\Edge\msedge.exe",
                           popen=lambda cmd: FakeProcess(cmd, log))

    assert main(["--fullscreen"], window=window) == 0
    cmd = log[0]
    assert cmd[0] == r"C:\Edge\msedge.exe" and cmd[1].startswith("--app=http://127.0.0.1:")
    assert "--start-fullscreen" in cmd and any(a.startswith("--user-data-dir=") for a in cmd)
    assert refused(cmd[1].removeprefix("--app="))


def test_browser_command_is_windowed_by_default():
    cmd = browser_command("edge", "http://127.0.0.1:1/", "P", False)
    assert cmd[:3] == ["edge", "--app=http://127.0.0.1:1/", "--user-data-dir=P"]
    assert "--window-size=1360,820" in cmd and "--start-fullscreen" not in cmd


def test_find_browser_tries_install_paths_then_the_path():
    env = {"ProgramFiles(x86)": r"C:\PF86", "ProgramFiles": r"C:\PF", "LOCALAPPDATA": r"C:\Local"}
    chrome = r"C:\PF\Google\Chrome\Application\chrome.exe"
    assert find_browser(env, exists=lambda p: p == chrome, which=lambda n: None) == chrome
    edge = r"C:\PF86\Microsoft\Edge\Application\msedge.exe"
    assert find_browser(env, exists=lambda p: p in (edge, chrome), which=lambda n: None) == edge
    on_path = {"google-chrome": "/usr/bin/google-chrome", "chromium": "/usr/bin/chromium"}
    assert find_browser({}, exists=lambda p: False, which=on_path.get) == "/usr/bin/google-chrome"
    assert find_browser({}, exists=lambda p: False, which=lambda n: None) is None


def test_nothing_to_open_prints_the_address_and_serves(capsys):
    seen = []

    def wait():
        url = capsys.readouterr().out.split("serving on ")[1].split()[0]
        seen.append((url, fetch(url)[0]))

    nothing = lambda url, fullscreen: open_window(url, fullscreen, webview_loader=lambda: None, browser_finder=lambda: None)
    assert main([], window=nothing, wait=wait) == 0
    url, status = seen[0]
    assert status == 200 and refused(url)


def test_no_window_never_opens_one():
    calls = []
    assert main(["--no-window"], window=lambda *a: pytest.fail("opened a window"), wait=lambda: calls.append(1)) == 0
    assert calls == [1]


def test_window_failure_still_stops_the_server():
    urls = []

    def broken(url, fullscreen):
        urls.append(url)
        raise RuntimeError("the window crashed")

    with pytest.raises(RuntimeError):
        main([], window=broken)
    assert refused(urls[0])


def test_port_in_use_is_an_error(capsys):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert main(["--port", str(port)], window=lambda *a: pytest.fail("no server, no window")) == 1
    assert f"cannot listen on 127.0.0.1:{port}" in capsys.readouterr().err
