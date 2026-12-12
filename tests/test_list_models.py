"""``scripts/list_models.py`` with generated tiny models."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import list_models  # noqa: E402


def write_model(path: Path, obs_dim: int) -> None:
    manifest = {
        "name": path.stem, "env_id": "Synthax-Goal-v0", "source": "test", "obs_dim": obs_dim, "action_dim": 2,
        "action_low": [-1, -1], "action_high": [1, 1], "obs_norm": None, "created": "2026-01-01T00:00:00+00:00",
    }
    np.savez(
        path, manifest=np.array(json.dumps(manifest)), activation=np.array("tanh"),
        w0=np.zeros((obs_dim, 2), dtype=np.float32), b0=np.zeros(2, dtype=np.float32),
    )


def test_models_are_listed_with_and_without_records(tmp_path, capsys):
    write_model(tmp_path / "trained.npz", 24)
    (tmp_path / "trained.json").write_text(json.dumps({"steps": 4096, "map_hash": "ab" * 32}))
    write_model(tmp_path / "bare.npz", 36)
    (tmp_path / "broken.npz").write_bytes(b"not a model")

    assert list_models.main(["--models", str(tmp_path), "--json"]) == 0
    rows = {r["name"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows["trained"]["env_id"] == "Synthax-Goal-v0"
    assert (rows["trained"]["obs_dim"], rows["trained"]["steps"], rows["trained"]["map_hash"]) == (24, 4096, "ab" * 32)
    assert (rows["bare"]["obs_dim"], rows["bare"]["steps"], rows["bare"]["map_hash"]) == (36, None, None)
    assert rows["broken"]["error"] and rows["broken"]["env_id"] is None
    assert rows["bare"]["bytes"] == (tmp_path / "bare.npz").stat().st_size

    assert list_models.main(["--models", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "4096" in out and "abababababab " in out and "INVALID" in out


def test_an_empty_folder_says_so(tmp_path, capsys):
    assert list_models.main(["--models", str(tmp_path)]) == 0
    assert "No .npz models" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []
