"""``scripts/backup_artifacts.py`` on a temporary tree."""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import backup_artifacts  # noqa: E402

WANTED = [
    "custom_maps/gap.json", "models/a.npz", "runs/goal_eval/e.json", "runs/r1/best_model.zip",
    "runs/r1/best_vecnormalize.pkl", "runs/r1/config.json", "runs/r1/model.zip", "runs/r1/progress.jsonl",
    "runs/r1/validation.csv", "runs/r1/vecnormalize.pkl", "runs/r1/worlds.json",
]
LEFT_OUT = [
    "runs/r1/checkpoints/c.zip", "runs/r1/tb/events", "runs/r1/train.log", "runs/r1/milestones/model.zip",
    "runs/top.log", "src/code.py",
]


def make_tree(root: Path) -> Path:
    for name in WANTED + LEFT_OUT:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"content of {name}")
    return root


def test_the_zip_holds_the_artifacts_with_true_hashes(tmp_path, capsys):
    root = make_tree(tmp_path / "repo")
    assert backup_artifacts.main(["--out", str(tmp_path / "out")], root=root) == 0
    [archive] = (tmp_path / "out").iterdir()
    assert archive.name.startswith("synthax-artifacts-") and archive.suffix == ".zip"
    assert f"{len(WANTED)} files" in capsys.readouterr().out
    with zipfile.ZipFile(archive) as zf:
        assert sorted(zf.namelist()) == sorted(WANTED + ["manifest.json"])
        entries = json.loads(zf.read("manifest.json"))["files"]
        assert [e["path"] for e in entries] == sorted(WANTED)
        for e in entries:
            data = (root / e["path"]).read_bytes()
            assert zf.read(e["path"]) == data
            assert e["size"] == len(data) and e["sha256"] == hashlib.sha256(data).hexdigest()


def test_the_default_folder_is_above_the_repository(tmp_path):
    root = make_tree(tmp_path / "repo")
    assert backup_artifacts.main([], root=root) == 0
    assert len(list(tmp_path.glob("synthax-artifacts-*.zip"))) == 1


def test_an_empty_tree_fails_and_writes_nothing(tmp_path, capsys):
    (tmp_path / "repo").mkdir()
    assert backup_artifacts.main(["--out", str(tmp_path / "out")], root=tmp_path / "repo") == 1
    assert "nothing to back up" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
