"""Helpers for the live-server tests: a real server on an ephemeral port, and urllib calls."""

import json
import urllib.error
import urllib.request

from synthax.server.http_server import SimServer, serve_in_thread


class Live:
    """A ``SimServer`` running in a thread; ``call`` returns ``(status, json)``."""

    def __init__(self, **kwargs):
        self.server = SimServer(port=0, **kwargs)
        self.thread = serve_in_thread(self.server)
        self.base = f"http://127.0.0.1:{self.server.port}"

    def request(self, method, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        h = {"Content-Type": "application/json"} if data is not None else {}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def call(self, method, path, body=None, **kw):
        status, _, data = self.request(method, path, body, **kw)
        return status, json.loads(data) if data else None

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
