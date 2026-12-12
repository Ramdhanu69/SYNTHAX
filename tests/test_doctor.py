"""``scripts/doctor.py`` with fake probes: statuses and exit codes."""

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import doctor  # noqa: E402

GOOD = doctor.Probes(
    python=lambda: (3, 11, 9),
    required_version=lambda name: "1.2.3",
    optional_version=lambda dist: "4.5",
    models=lambda: [("a.npz", None)],
    custom_maps=lambda: 3,
    port_free=lambda port: True,
    git=lambda: "commit abc1234, tag v1",
    free_bytes=lambda: 50 * 1024**3,
)


def statuses(probes):
    return {r.name: r.status for r in doctor.run_checks(probes)}


def boom(*args):
    raise ImportError("broken")


def test_everything_present_passes(capsys):
    assert doctor.main([], GOOD) == 0
    out = capsys.readouterr().out
    assert "0 required item(s) failed, 0 warning(s)." in out
    assert "3 in custom_maps/" in out and "commit abc1234" in out and "50.0 GiB" in out


def test_missing_optional_things_only_warn():
    probes = replace(
        GOOD,
        optional_version=lambda dist: None,
        models=lambda: [("a.npz", None), ("bad.npz", "no manifest")],
        port_free=lambda port: False,
        git=boom,
        free_bytes=lambda: 1024**3,
    )
    assert doctor.main([], probes) == 0
    got = statuses(probes)
    for name in ("pywebview", "torch", "stable-baselines3", "model bad.npz", "port 8765", "git", "disk space"):
        assert got[name] == "warn", name
    assert got["model a.npz"] == "pass"
    assert statuses(replace(GOOD, models=lambda: []))["models"] == "warn"


def test_a_required_package_or_an_old_python_fails():
    broken = replace(GOOD, required_version=boom)
    assert doctor.main([], broken) == 1
    assert statuses(broken)["pybullet"] == "FAIL"
    old = replace(GOOD, python=lambda: (3, 9, 18))
    assert doctor.main([], old) == 1
    assert statuses(old)["Python"] == "FAIL"


def test_the_real_probes_answer():
    assert doctor.port_free(0)
    assert doctor.required_version("numpy")
    assert doctor.custom_maps() >= 0
