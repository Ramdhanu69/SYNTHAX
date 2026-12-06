"""``synthax.models.registry``: folder scan, uploads, ids and compatibility."""

import numpy as np
import pytest

from synthax.models.adapter import ModelError
from synthax.models.numpy_mlp import NumpyMLP
from synthax.models.policy_file import PolicyFile
from synthax.models.registry import ModelRegistry, check_compatible
from synthax.sim.junction_env import JunctionEnv


def mlp(obs_dim=39, action_dim=2, name="tiny"):
    manifest = {
        "name": name, "env_id": "Synthax-Junction-v0", "obs_dim": obs_dim, "action_dim": action_dim,
        "action_low": [-1.0] * action_dim, "action_high": [1.0] * action_dim, "obs_norm": None,
        "created": "2026-12-01T10:00:00+00:00", "source": "numpy",
    }
    rng = np.random.default_rng(0)
    return NumpyMLP(manifest, [(rng.normal(size=(obs_dim, 4)), np.zeros(4)), (rng.normal(size=(4, action_dim)), np.zeros(action_dim))], "tanh")


@pytest.fixture(scope="module")
def env():
    e = JunctionEnv(0)
    e.reset(seed=1, options={"level_seed": 1})
    yield e
    e.close()


def test_the_folder_is_created_with_its_own_gitignore(tmp_path):
    reg = ModelRegistry(tmp_path / "models")
    assert [e["id"] for e in reg.entries()] == ["oracle", "random", "zero", "path"]
    assert (tmp_path / "models" / ".gitignore").read_text() == "*\n!.gitignore\n"


def test_listing_and_compatibility(tmp_path, env):
    d = tmp_path / "models"
    reg = ModelRegistry(d)
    reg.ensure_dir()
    mlp(39, 2, "fits").save(d / "good.npz")
    mlp(23, 2, "phase5").save(d / "old.npz")
    (d / "broken.npz").write_bytes(b"not a zip")
    (d / "bad name.npz").write_bytes(b"ignored: not a valid stem")
    entries = {e["id"]: e for e in reg.entries(env)}
    assert set(entries) == {"oracle", "random", "zero", "path", "npz:good", "npz:old", "npz:broken"}
    assert entries["npz:good"]["compatible"] and entries["npz:good"]["name"] == "fits"
    assert entries["npz:good"]["layers"] == [4, 2] and entries["npz:good"]["manifest"]["obs_dim"] == 39
    assert not entries["npz:old"]["compatible"]
    assert "observes 23 values but this environment gives 39" in entries["npz:old"]["reason"]
    assert "wrong magic" in entries["npz:broken"]["error"]
    assert entries["oracle"]["compatible"] and entries["zero"]["reason"] is None
    assert "compatible" not in {e["id"]: e for e in reg.entries()}["npz:good"]


def test_check_compatible_names_both_sizes():
    check_compatible(mlp().manifest, 39, 2)
    with pytest.raises(ModelError, match=r"observes 39 values but this environment gives 23; it outputs 2 actions but this environment takes 3"):
        check_compatible(mlp().manifest, 23, 3)


def test_factories(tmp_path, env):
    d = tmp_path / "models"
    reg = ModelRegistry(d)
    reg.ensure_dir()
    mlp(39, 2).save(d / "good.npz")
    mlp(23, 2).save(d / "old.npz")
    model = reg.factory("npz:good")(env, 0)
    assert model(np.zeros(39)).shape == (2,)
    with pytest.raises(ModelError, match="does not fit"):
        reg.factory("npz:old")(env, 0)
    assert reg.factory("zero")(env, 0)(np.zeros(39)).tolist() == [0.0, 0.0]
    for bad in ("npz:../good", "npz:missing", "good.npz", "policy-file", 5):
        with pytest.raises(ModelError):
            reg.factory(bad)


def test_the_cache_follows_file_changes(tmp_path):
    d = tmp_path / "models"
    reg = ModelRegistry(d)
    reg.ensure_dir()
    mlp(39, 2, "first").save(d / "m.npz")
    assert reg.entries()[-1]["name"] == "first"
    mlp(39, 2, "second-version").save(d / "m.npz")  # a different size, so a different key
    assert reg.entries()[-1]["name"] == "second-version"


def test_uploads_get_generated_names(tmp_path):
    d = tmp_path / "models"
    reg = ModelRegistry(d)
    reg.ensure_dir()
    src = tmp_path / "x.npz"
    mlp().save(src)
    mid = reg.add(src.read_bytes())
    assert mid.startswith("npz:upload-") and (d / (mid[4:] + ".npz")).is_file()
    with pytest.raises(ModelError):
        reg.add(b"PK\x03\x04junk")
    assert sorted(p.name for p in d.iterdir()) == [".gitignore", mid[4:] + ".npz"]


def test_a_policy_file_is_listed(tmp_path, env):
    path = tmp_path / "mine.py"
    path.write_text("def act(obs):\n    return [0.0, 0.1]\n")
    reg = ModelRegistry(tmp_path / "models", PolicyFile(path))
    entry = {e["id"]: e for e in reg.entries(env)}["policy-file"]
    assert entry["name"] == "mine.py" and entry["compatible"]
    assert reg.factory("policy-file")(env, 0)(np.zeros(39)).tolist() == pytest.approx([0.0, 0.1])
