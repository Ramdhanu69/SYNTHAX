"""``synthax.models.adapter``: the manifest validator and the guarded adapter call."""

import numpy as np
import pytest

from synthax.models.adapter import ModelAdapter, ModelError, checked_action, validate_manifest


def manifest(**over):
    m = {
        "name": "tiny",
        "env_id": "Synthax-Junction-v0",
        "obs_dim": 3,
        "action_dim": 2,
        "action_low": [-1.0, -1.0],
        "action_high": [1.0, 1.0],
        "obs_norm": None,
        "created": "2026-12-01T10:00:00+00:00",
        "source": "numpy",
    }
    m.update(over)
    return m


def test_a_good_manifest_round_trips():
    assert validate_manifest(manifest()) == manifest()
    norm = {"mean": [0, 0, 1], "std": [1, 2, 3], "clip": 10}
    out = validate_manifest(manifest(obs_norm=norm))
    assert out["obs_norm"] == {"mean": [0.0, 0.0, 1.0], "std": [1.0, 2.0, 3.0], "clip": 10.0}


@pytest.mark.parametrize(
    "over, needle",
    [
        ({"obs_dim": True}, "obs_dim"),
        ({"obs_dim": 0}, "obs_dim"),
        ({"obs_dim": 3.0}, "obs_dim"),
        ({"action_dim": 65}, "action_dim"),
        ({"action_low": [-1.0]}, "action_low"),
        ({"action_low": [-1.0, float("nan")]}, "action_low"),
        ({"action_high": [1.0, -1.0]}, "action_high"),
        ({"name": ""}, "name"),
        ({"name": "x" * 101}, "name"),
        ({"env_id": 5}, "env_id"),
        ({"created": "yesterday"}, "created"),
        ({"created": 5}, "created"),
        ({"source": None}, "source"),
        ({"obs_norm": {"mean": [0, 0, 0], "std": [1, 1, 1]}}, "obs_norm"),
        ({"obs_norm": {"mean": [0, 0], "std": [1, 1, 1], "clip": 5}}, "obs_norm.mean"),
        ({"obs_norm": {"mean": [0, 0, 0], "std": [1, 0, 1], "clip": 5}}, "obs_norm.std"),
        ({"obs_norm": {"mean": [0, 0, 0], "std": [1, 1, 1], "clip": -1}}, "obs_norm.clip"),
        ({"obs_norm": {"mean": [0, 0, 0], "std": [1, 1, 1], "clip": True}}, "obs_norm.clip"),
        ({"extra": 1}, "extra"),
    ],
)
def test_bad_manifests_name_the_key(over, needle):
    with pytest.raises(ModelError, match=needle):
        validate_manifest(manifest(**over))


def test_the_exploration_noise_is_optional_and_checked():
    assert "action_std" not in validate_manifest(manifest())
    assert validate_manifest(manifest(action_std=[1, 0.5]))["action_std"] == [1.0, 0.5]
    for bad in ([1.0], [1.0, -0.1], [1.0, 11.0], [1.0, float("inf")], None):
        with pytest.raises(ModelError, match="action_std"):
            validate_manifest(manifest(action_std=bad))


def test_missing_keys_and_non_objects():
    m = manifest()
    del m["source"]
    with pytest.raises(ModelError, match="source: required"):
        validate_manifest(m)
    with pytest.raises(ModelError, match="JSON object"):
        validate_manifest([1, 2])


def test_checked_action():
    assert checked_action([0.5, -0.5], 2).dtype == np.float32
    for bad, needle in (([1.0], "expected 2"), ([1.0, np.nan], "NaN"), ("ab", "numeric"), ([[1.0, 2.0], [3.0, 4.0]], "expected 2")):
        with pytest.raises(ModelError, match=needle):
            checked_action(bad, 2)


class Broken(ModelAdapter):
    metadata = {"name": "broken"}
    action_dim = 2

    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def act(self, obs):
        if self.error:
            raise self.error
        return self.result


def test_calling_an_adapter_guards_its_failures():
    assert np.array_equal(Broken([1, 2])(np.zeros(3)), np.array([1, 2], dtype=np.float32))
    with pytest.raises(ModelError, match="broken: ZeroDivisionError"):
        Broken(error=ZeroDivisionError("oops"))(np.zeros(3))
    with pytest.raises(ModelError, match="expected 2"):
        Broken([1, 2, 3])(np.zeros(3))
    Broken().reset()  # the default reset does nothing
    with pytest.raises(ModelError, match="NotImplementedError"):
        ModelAdapter.__call__(type("Bare", (ModelAdapter,), {"metadata": {}, "action_dim": 1})(), np.zeros(1))
