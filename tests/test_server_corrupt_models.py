"""Damaged files in models/ are listed as unusable, with a reason, and never break the list or anything else."""

import io
import os
import zipfile

import numpy as np
import pytest
from server_helpers import Live
from test_server_models import mlp_bytes

from synthax.models.numpy_mlp import MAX_FILE

GOOD = mlp_bytes(39, 2, "fine")


def pickled():
    buffer = io.BytesIO()
    np.savez(buffer, w0=np.array([{"a": 1}], dtype=object))
    return buffer.getvalue()


def with_entries(**arrays):
    buffer = io.BytesIO()
    np.savez(buffer, **arrays)
    return buffer.getvalue()


def flipped(at):
    data = bytearray(GOOD)
    for i in range(at, at + 8):
        data[i] ^= 0xFF
    return bytes(data)


def zip_of_junk():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("../evil.npy", b"x")
        z.writestr("manifest.npy", b"y")
    return buffer.getvalue()


# name -> bytes; every one of them must be reported with an error
DAMAGED = {
    "empty": b"",
    "text": b"this is not a model",
    "noise": os.urandom(300),
    "pk_then_noise": b"PK\x03\x04" + os.urandom(300),
    "cut_early": GOOD[:40],
    "cut_half": GOOD[: len(GOOD) // 2],
    "cut_late": GOOD[:-30],
    "pickled_objects": pickled(),
    "wrong_arrays": with_entries(a=np.zeros(3), b=np.ones(2)),
    "junk_entries": zip_of_junk(),
    "too_big": b"PK\x03\x04" + bytes(MAX_FILE + 1),
}


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    models = tmp_path_factory.mktemp("corrupt_models") / "models"
    models.mkdir()
    (models / "fine.npz").write_bytes(GOOD)
    for name, data in DAMAGED.items():
        (models / f"{name}.npz").write_bytes(data)
    (models / "a_folder.npz").mkdir()
    (models / "flipped_middle.npz").write_bytes(flipped(len(GOOD) // 2))
    server = Live(models_dir=models)
    yield server
    server.close()


@pytest.mark.parametrize("scene", ["junction", "drone"])
def test_the_list_answers_and_names_what_is_wrong(live, scene):
    status, body = live.call("GET", f"/api/models?scene={scene}")
    assert status == 200
    entries = {m["id"]: m for m in body["models"]}
    for name in DAMAGED:
        entry = entries[f"npz:{name}"]
        assert entry["kind"] == "npz" and isinstance(entry["error"], str) and entry["error"], name
        assert "compatible" not in entry
        assert len(entry["error"]) < 300, name
    assert "npz:a_folder" not in entries
    assert "npz:flipped_middle" in entries  # damaged or still readable, but listed either way
    assert {"oracle", "random", "zero"} <= set(entries)


def test_the_good_model_beside_them_still_fits(live):
    entries = {m["id"]: m for m in live.call("GET", "/api/models")[1]["models"]}
    assert entries["npz:fine"]["compatible"] is True and entries["npz:fine"]["name"] == "fine"


@pytest.mark.parametrize("name", sorted(DAMAGED))
def test_a_damaged_model_cannot_be_used_and_says_why(live, name):
    status, body = live.call("POST", "/api/sessions", {"scene": "junction", "driver": f"model:npz:{name}"})
    assert status == 400 and body["error"], body
    status, body = live.call("POST", "/api/eval", {"models": [f"npz:{name}"], "episodes": 1})
    assert status == 400 and body["error"], body


def test_the_server_is_fine_after_all_of_that(live):
    status, view = live.call("POST", "/api/sessions", {"scene": "junction", "driver": "model:npz:fine"})
    assert status == 201
    assert live.call("POST", f"/api/sessions/{view['id']}/control", {"cmd": "step", "n": 3})[0] == 200
