"""``scripts/restore_artifacts.py``: round trip, tampered zips and traversal attempts."""

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import backup_artifacts  # noqa: E402
import restore_artifacts  # noqa: E402

FILES = {"models/a.npz": b"model", "custom_maps/m.json": b"map", "runs/r1/model.zip": b"run"}


def write_zip(path: Path, files: dict[str, bytes], listed: dict[str, bytes] | None = None) -> Path:
    """A backup zip holding ``files``, with a manifest describing ``listed`` (default: the same)."""
    entries = [{"path": n, "size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in (listed or files).items()]
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        zf.writestr("manifest.json", json.dumps({"files": entries}))
    return path


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_a_backup_comes_back_and_existing_files_are_kept_unless_forced(tmp_path, capsys):
    source, target = tmp_path / "source", tmp_path / "target"
    for name, data in FILES.items():
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_bytes(data)
    archive, _ = backup_artifacts.backup(source, tmp_path / "out")
    (target / "models").mkdir(parents=True)
    (target / "models/a.npz").write_bytes(b"newer")

    assert restore_artifacts.main([str(archive)], root=target) == 0
    assert "2 files restored, 1 existing files kept" in capsys.readouterr().out
    assert tree(target) == {**FILES, "models/a.npz": b"newer"}

    assert restore_artifacts.main([str(archive), "--force"], root=target) == 0
    assert tree(target) == FILES


def test_a_tampered_zip_writes_nothing(tmp_path, capsys):
    changed = {**FILES, "runs/r1/model.zip": b"RUN"}  # same size, other bytes, listed last
    archive = write_zip(tmp_path / "t.zip", changed, listed=FILES)
    assert restore_artifacts.main([str(archive)], root=tmp_path / "target") == 1
    assert "does not match its recorded hash" in capsys.readouterr().err
    assert not (tmp_path / "target").exists()


@pytest.mark.parametrize("name", [
    "models/../../evil.txt", "../evil.txt", "/evil.txt", "C:/evil.txt", "models\\..\\..\\evil.txt",
    "models/.. /evil.txt", "src/synthax/evil.py", "models/a:stream",
])
def test_traversal_and_foreign_folders_are_refused(tmp_path, capsys, name):
    archive = write_zip(tmp_path / "t.zip", {"models/ok.npz": b"ok", name: b"evil"})
    assert restore_artifacts.main([str(archive)], root=tmp_path / "a" / "b") == 1
    assert "Restore failed" in capsys.readouterr().err
    assert [p.name for p in tmp_path.rglob("*")] == ["t.zip"]


def test_an_unlisted_file_and_a_non_zip_are_refused(tmp_path):
    extra = write_zip(tmp_path / "x.zip", {**FILES, "models/extra.npz": b"?"}, listed=FILES)
    (tmp_path / "junk.zip").write_bytes(b"not a zip")
    for archive in (extra, tmp_path / "junk.zip", tmp_path / "missing.zip"):
        assert restore_artifacts.main([str(archive)], root=tmp_path / "target") == 1
    assert not (tmp_path / "target").exists()
