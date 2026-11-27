"""``python -m synthax.server``: listens on 127.0.0.1 only and serves the API."""

import json
import socket
import subprocess
import sys
import urllib.request

import pytest

from synthax.server.__main__ import main


def test_cli_serves_on_loopback(tmp_path):
    (tmp_path / "corridor.json").write_bytes(open("scenes/corridor.json", "rb").read())
    proc = subprocess.Popen(
        [sys.executable, "-m", "synthax.server", "--port", "0", "--scenes", str(tmp_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        line = proc.stdout.readline().strip()
        assert line.startswith("serving on http://127.0.0.1:"), (line, proc.stderr.read() if proc.poll() is not None else "")
        base = line.split()[-1].rstrip("/")
        port = int(base.rsplit(":", 1)[1])
        with urllib.request.urlopen(base + "/api/scenes", timeout=10) as resp:
            ids = [e["id"] for e in json.loads(resp.read())["scenes"]]
        assert ids[0] == "file:corridor"
        assert _listening(port) == ["127.0.0.1"]  # not on the machine's other addresses
    finally:
        proc.terminate()
        proc.wait(10)


def _listening(port):
    """Addresses the port answers on, of 127.0.0.1 and this machine's other addresses."""
    out = []
    candidates = ["127.0.0.1"]
    try:
        candidates += [a for a in socket.gethostbyname_ex(socket.gethostname())[2] if not a.startswith("127.")]
    except OSError:
        pass
    for addr in candidates:
        try:
            with socket.create_connection((addr, port), timeout=0.5):
                out.append(addr)
        except OSError:
            pass
    return out


def test_bad_port_and_busy_port(capsys):
    with pytest.raises(SystemExit):
        main(["--port", "70000"])
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert main(["--port", str(port)]) == 1
    assert "cannot listen" in capsys.readouterr().err
