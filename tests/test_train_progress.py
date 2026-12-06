"""synthax.train.progress: the summary of a run's progress.jsonl."""

import json

import pytest

from synthax.train.progress import MAX_POINTS, STAGE_TEXT, read_lines, stage_text, summarize


def line(step, wall, stage, stage_success=0.5, success=0.4, episodes=10):
    return {"step": step, "wall_seconds": wall, "stage": stage, "stage_success": stage_success, "episodes": episodes,
            "success": success, "collision": 0.5, "timeout": 0.1, "mean_return": 1.0}


def write(path, rows, tail=""):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows) + tail)


def test_summary_of_a_running_custom_map(tmp_path):
    path = tmp_path / "progress.jsonl"
    rows = [line(4096 * (i + 1), 4.0 * (i + 1), "a" if i < 5 else "b") for i in range(20)]
    write(path, rows)
    s = summarize(path, "custom", 1_000_000)
    assert s["step"] == 4096 * 20 and s["stage"] == "b" and s["stage_number"] == 2 and s["stage_count"] == 6
    assert s["stage_text"] == "Learning to reach the goal on an empty road"
    assert s["steps_per_second"] == pytest.approx(1024.0)
    assert s["eta_seconds"] == pytest.approx((1_000_000 - 4096 * 20) / 1024.0)
    assert s["stage_changes"] == [{"step": 4096, "stage": "a"}, {"step": 4096 * 6, "stage": "b"}]
    assert [p["step"] for p in s["series"]] == [r["step"] for r in rows]
    assert s["series"][0] == {"step": 4096, "success": 0.4, "stage_success": 0.5, "stage": "a"}
    assert s["stage_success"] == 0.5 and s["success"] == 0.4 and s["episodes"] == 10


def test_speed_uses_recent_lines_only(tmp_path):
    path = tmp_path / "progress.jsonl"
    slow = [line(1000 * (i + 1), 10.0 * (i + 1), "a") for i in range(10)]  # 100 steps/s
    fast = [line(10_000 + 1000 * (i + 1), 100.0 + 0.5 * (i + 1), "a") for i in range(10)]  # 2000 steps/s
    write(path, slow + fast)
    assert summarize(path, "custom", 100_000)["steps_per_second"] == pytest.approx(2000.0)


def test_a_truncated_last_line_is_skipped(tmp_path):
    path = tmp_path / "progress.jsonl"
    write(path, [line(4096, 2.0, "a"), line(8192, 4.0, "a")], tail='{"step": 12288, "wall_sec')
    assert [r["step"] for r in read_lines(path)] == [4096, 8192]
    assert summarize(path, "junction", 10_000)["step"] == 8192


def test_empty_and_missing_files(tmp_path):
    (tmp_path / "empty.jsonl").write_text("")
    for name in ("empty.jsonl", "missing.jsonl"):
        s = summarize(tmp_path / name, "junction", 5000)
        assert s["series"] == [] and s["stage_changes"] == [] and s["step"] == 0
        assert s["stage"] is None and s["stage_text"] == "Starting up" and s["stage_count"] == 4
        assert s["steps_per_second"] is None and s["eta_seconds"] is None


def test_one_line_has_no_speed_and_eta_never_negative(tmp_path):
    path = tmp_path / "progress.jsonl"
    write(path, [line(4096, 3.0, "c")])
    s = summarize(path, "junction", 1000)
    assert s["steps_per_second"] is None and s["stage_text"] == "Learning to handle traffic"
    write(path, [line(4096, 3.0, "c"), line(8192, 5.0, "c")])
    assert summarize(path, "junction", 1000)["eta_seconds"] == 0


def test_long_runs_are_thinned_but_keep_stage_changes_and_the_last_point(tmp_path):
    path = tmp_path / "progress.jsonl"
    rows = [line(100 * (i + 1), i + 1.0, "a" if i < 1234 else "b") for i in range(3001)]
    write(path, rows)
    steps = [p["step"] for p in summarize(path, "custom", 10**6)["series"]]
    assert len(steps) <= MAX_POINTS + 2
    assert 123500 in steps and steps[-1] == 300100 and steps == sorted(steps)


def test_stage_words():
    assert set(STAGE_TEXT["custom"]) == {"a", "b", "c1", "c2", "c3", "d"} and set(STAGE_TEXT["junction"]) == set("abcd")
    assert stage_text("junction", "a") == "Learning to reach the goal on an empty road"
    assert stage_text("custom", "c2") == "Learning to steer around obstacles (two thirds of them)"
    assert stage_text("custom", "zz") == "Stage zz"
