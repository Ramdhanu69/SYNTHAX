"""``synthax.models.policy_file``: loading, reset, the timeout guard and exception capture."""

import types

import numpy as np
import pytest

from synthax.models.adapter import ModelError
from synthax.models.policy_file import PolicyFile

ENV = types.SimpleNamespace(action_space=types.SimpleNamespace(shape=(2,)))


def write(tmp_path, body, name="policy.py"):
    path = tmp_path / name
    path.write_text(body)
    return path


def test_act_and_reset(tmp_path):
    path = write(tmp_path, "calls = []\ndef reset():\n    calls.append('reset')\ndef act(obs):\n    calls.append(float(obs[0]))\n    return [0.5, -obs[0]]\n")
    model = PolicyFile(path)(ENV, 0)
    model.reset()
    assert model(np.array([0.25, 0.0])).tolist() == [0.5, -0.25]
    assert model.metadata["source"] == "policy-file" and model.metadata["name"] == "policy.py"
    obs = np.array([1.0, 2.0])
    model(obs)
    assert obs.tolist() == [1.0, 2.0]  # the file gets a copy


def test_reset_is_optional(tmp_path):
    model = PolicyFile(write(tmp_path, "def act(obs):\n    return (0, 0)\n"))(ENV, 0)
    model.reset()
    assert model(np.zeros(3)).tolist() == [0.0, 0.0]


def test_exceptions_and_bad_actions_become_model_errors(tmp_path):
    path = write(tmp_path, "import sys\ndef act(obs):\n    if obs[0] > 0:\n        sys.exit(3)\n    raise KeyError('steer')\n")
    model = PolicyFile(path)(ENV, 0)
    with pytest.raises(ModelError, match="act raised KeyError"):
        model(np.zeros(1))
    with pytest.raises(ModelError, match="act raised SystemExit"):
        model(np.ones(1))
    bad = PolicyFile(write(tmp_path, "def act(obs):\n    return [1, 2, 3]\n", "bad.py"))(ENV, 0)
    with pytest.raises(ModelError, match="expected 2"):
        bad(np.zeros(1))


def test_a_slow_call_times_out_and_the_model_stays_refused(tmp_path):
    path = write(tmp_path, "import time\ndef act(obs):\n    time.sleep(2)\n    return [0, 0]\n")
    model = PolicyFile(path, timeout=0.1)(ENV, 0)
    with pytest.raises(ModelError, match="longer than 0.1 s"):
        model(np.zeros(1))
    with pytest.raises(ModelError, match="earlier call timed out"):
        model(np.zeros(1))


@pytest.mark.parametrize(
    "body, needle",
    [
        ("x = 1\n", "must define act"),
        ("act = 5\n", "must define act"),
        ("def act(obs):\n    return obs\nreset = 3\n", "reset must be a function"),
        ("def act(obs) return\n", "SyntaxError"),
        ("raise RuntimeError('boom')\n", "RuntimeError: boom"),
    ],
)
def test_bad_files_are_refused_at_load(tmp_path, body, needle):
    with pytest.raises(ModelError, match=needle):
        PolicyFile(write(tmp_path, body))


def test_only_existing_python_files(tmp_path):
    with pytest.raises(ModelError, match=".py file"):
        PolicyFile(tmp_path / "missing.py")
    with pytest.raises(ModelError, match=".py file"):
        PolicyFile(write(tmp_path, "def act(o): return o\n", "policy.txt"))
