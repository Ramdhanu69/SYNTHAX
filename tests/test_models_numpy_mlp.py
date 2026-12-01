"""``synthax.models.numpy_mlp``: forward pass, save/load, and rejection of malformed files."""

import io
import json
import math
import pickle
import zipfile

import numpy as np
import pytest

from synthax.models.adapter import ModelError
from synthax.models.numpy_mlp import MAX_FILE, NumpyMLP, load_mlp, load_mlp_bytes, read_npz

W0 = np.array([[1.0, -1.0], [0.5, 2.0]])
B0 = np.array([0.0, 1.0])
W1 = np.array([[0.25], [-0.5]])
B1 = np.array([0.1])


def manifest(**over):
    m = {
        "name": "tiny", "env_id": "Synthax-Junction-v0", "obs_dim": 2, "action_dim": 1,
        "action_low": [-2.0], "action_high": [2.0], "obs_norm": None,
        "created": "2026-12-01T10:00:00+00:00", "source": "numpy",
    }
    m.update(over)
    return m


def tiny(activation="relu", **over):
    return NumpyMLP(manifest(**over), [(W0, B0), (W1, B1)], activation)


def npz_bytes(**arrays):
    buf = io.BytesIO()
    np.savez(buf, **arrays)
    return buf.getvalue()


def good_arrays(**over):
    arrays = {"manifest": np.array(json.dumps(manifest())), "activation": np.array("relu"), "w0": W0, "b0": B0, "w1": W1, "b1": B1}
    arrays.update(over)
    return arrays


def test_forward_pass_matches_hand_computation():
    # obs (1, 2): hidden pre-activation (1 + 1, -1 + 4 + 1) = (2, 4)
    assert tiny("relu").act(np.array([1.0, 2.0]))[0] == pytest.approx(0.25 * 2 - 0.5 * 4 + 0.1, abs=1e-6)
    assert tiny("tanh").act(np.array([1.0, 2.0]))[0] == pytest.approx(0.25 * math.tanh(2) - 0.5 * math.tanh(4) + 0.1, abs=1e-6)
    # relu zeroes the negative unit: obs (-1, 0) gives (-1, 2)
    assert tiny("relu").act(np.array([-1.0, 0.0]))[0] == pytest.approx(-0.5 * 2 + 0.1, abs=1e-6)


def test_actions_are_clipped_and_observations_normalised():
    assert tiny("relu", action_low=[-1.0], action_high=[1.0]).act(np.array([1.0, 2.0]))[0] == -1.0
    norm = {"mean": [1.0, 0.0], "std": [2.0, 1.0], "clip": 1.5}
    # obs (5, 2) -> ((5 - 1) / 2, 2) = (2, 2) -> clipped to (1.5, 1.5); pre (2.25, 2.5)
    out = tiny("relu", obs_norm=norm).act(np.array([5.0, 2.0]))[0]
    assert out == pytest.approx(0.25 * 2.25 - 0.5 * 2.5 + 0.1, abs=1e-6)


def test_save_load_round_trip(tmp_path):
    norm = {"mean": [1.0, 0.0], "std": [2.0, 1.0], "clip": 5.0}
    model = tiny("tanh", obs_norm=norm)
    model.save(tmp_path / "m.npz")
    back = load_mlp(tmp_path / "m.npz")
    assert back.manifest == model.manifest and back.activation == "tanh" and back.metadata["layers"] == [2, 1]
    obs = np.random.default_rng(0).normal(size=(20, 2))
    for o in obs:
        assert np.array_equal(back.act(o), model.act(o))


def test_wrong_observation_size_is_a_model_error():
    with pytest.raises(ModelError, match="observation"):
        tiny().act(np.zeros(3))


@pytest.mark.parametrize(
    "over, needle",
    [
        ({"w0": np.zeros((3, 2))}, "w0: expected shape"),
        ({"b0": np.zeros(3)}, "b0: expected shape"),
        ({"w1": np.zeros((2, 2)), "b1": np.zeros(2)}, "w1: expected shape"),
        ({"w0": np.array([[np.nan, 0.0], [0.0, 0.0]])}, "NaN"),
        ({"b1": np.array([np.inf])}, "NaN"),
        ({"activation": np.array("sigmoid")}, "activation"),
        ({"manifest": np.array("{not json")}, "not valid JSON"),
        ({"manifest": np.array(json.dumps(manifest(obs_dim=0)))}, "obs_dim"),
        ({"w0": np.array([["a", "b"], ["c", "d"]])}, "float"),
        ({"w0": np.zeros((2, 2), dtype=np.int64)}, "float or text"),
        ({"w3": np.zeros((1, 1))}, "missing or out of sequence"),
    ],
)
def test_malformed_files_are_rejected(over, needle):
    with pytest.raises(ModelError, match=needle):
        load_mlp_bytes(npz_bytes(**good_arrays(**over)))


@pytest.mark.parametrize("key", ["manifest", "activation", "b1"])
def test_missing_keys_are_rejected(key):
    arrays = good_arrays()
    del arrays[key]
    with pytest.raises(ModelError, match=f"{key}: missing"):
        load_mlp_bytes(npz_bytes(**arrays))


def test_unsafe_and_oversized_files_are_rejected(tmp_path):
    with pytest.raises(ModelError, match="unexpected entry"):
        read_npz(npz_bytes(evil=np.zeros(1)))
    with pytest.raises(ModelError, match="float or text"):
        read_npz(npz_bytes(w0=np.array([{"a": 1}], dtype=object)))
    with pytest.raises(ModelError, match="wrong magic"):
        read_npz(pickle.dumps({"w0": [1, 2]}))
    with pytest.raises(ModelError, match="at most"):
        read_npz(b"PK\x03\x04" + bytes(MAX_FILE))
    big = tmp_path / "big.npz"
    big.write_bytes(b"PK\x03\x04" + bytes(MAX_FILE))
    with pytest.raises(ModelError, match="at most"):
        load_mlp(big)
    with pytest.raises(ModelError, match="not a readable"):
        read_npz(b"PK\x03\x04" + b"garbage" * 10)


def test_zip_bombs_and_lying_headers_are_rejected():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z, z.open("w0.npy", "w", force_zip64=True) as f:
        chunk = bytes(1 << 20)
        for _ in range(80):
            f.write(chunk)
    assert len(buf.getvalue()) < 1 << 20
    with pytest.raises(ModelError, match="unpacks to"):
        read_npz(buf.getvalue())
    # A header that claims a huge shape over a few bytes of data: refused before allocating.
    header = io.BytesIO()
    np.lib.format.write_array_header_1_0(header, {"descr": "<f8", "fortran_order": False, "shape": (10**9, 10**3)})
    lying = io.BytesIO()
    with zipfile.ZipFile(lying, "w") as z:
        z.writestr("w0.npy", header.getvalue() + bytes(16))
    with pytest.raises(ModelError, match="header does not match"):
        read_npz(lying.getvalue())
