"""The wire-up pass: the new client modules are served like the others, and malicious
model uploads are refused cleanly (nothing saved, nothing run, the server carries on)."""

import io
import pickle
import zipfile

import numpy as np
import pytest
from server_helpers import Live

NEW_MODULES = ["dashboard", "models", "evalpanel", "compare", "episodes"]


@pytest.fixture
def live(tmp_path):
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models")
    yield server
    server.close()


def upload(live, data, filename="model.npz"):
    return live.call("POST", f"/api/models/upload?filename={filename}", raw=data, headers={"Content-Type": "application/octet-stream"})


@pytest.mark.parametrize("name", NEW_MODULES)
def test_new_modules_are_served_as_javascript(live, name):
    status, headers, body = live.request("GET", f"/static/js/{name}.js")
    assert status == 200 and headers["Content-Type"] == "text/javascript; charset=utf-8" and body.startswith(b"//")
    assert headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    ["/static/js/../js/models.js", "/static/js/%2e%2e/app.js", "/static/js/models.js%00.html", "/static/js/sub/models.js", "/static/..%2F..%2Fmodels%2F.gitignore", "/static/js/models.mjs"],
)
def test_traversal_still_refused(live, path):
    assert live.request("GET", path)[0] == 404


def bomb():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z, z.open("w0.npy", "w", force_zip64=True) as f:
        for _ in range(100):
            f.write(bytes(1 << 20))
    return buf.getvalue()


class Boom:
    def __reduce__(self):  # would run on unpickling; the server must never unpickle
        return (print, ("pickle executed",))


def object_npz():
    buf = io.BytesIO()
    np.savez(buf, manifest=np.array("{}"), w0=np.array([Boom()], dtype=object))
    return buf.getvalue()


@pytest.mark.parametrize(
    "data, needle",
    [
        (b"\x89PNG\r\n\x1a\n" + bytes(64), "wrong magic"),
        (b"MZ\x90\x00" + bytes(64), "wrong magic"),
        (pickle.dumps({"w0": np.zeros(3), "boom": Boom()}), "wrong magic"),
        (b"PK\x03\x04" + pickle.dumps(Boom()), "not a readable"),
        (bomb(), "unpacks to"),
        (object_npz(), "float or text"),
    ],
    ids=["png", "exe", "pickle", "pickle-behind-zip-magic", "zip-bomb", "object-array"],
)
def test_malicious_uploads_are_refused(live, tmp_path, capfd, data, needle):
    status, body = upload(live, data)
    assert status == 400 and needle in body["error"]
    assert not list(tmp_path.rglob("*.npz"))
    assert "pickle executed" not in capfd.readouterr().out
    assert live.call("GET", "/api/models")[0] == 200


def test_a_pickle_renamed_npz_in_the_folder_is_listed_as_invalid(live, tmp_path):
    folder = tmp_path / "models"
    folder.mkdir()
    (folder / "trap.npz").write_bytes(pickle.dumps(Boom()))
    status, body = live.call("GET", "/api/models")
    entry = {m["id"]: m for m in body["models"]}["npz:trap"]
    assert status == 200 and "wrong magic" in entry["error"]
    status, body = live.call("POST", "/api/sessions", {"scene": "junction", "driver": "model:npz:trap"})
    assert status == 400 and "wrong magic" in body["error"]
