"""Evaluation jobs (``synthax.server.evaljobs``): specs, results, paired comparison, replay."""

import math
import time

import numpy as np
import pytest
from server_helpers import Live

from synthax.eval.stats import permutation_p
from synthax.models.policy_file import PolicyFile
from synthax.server.evaljobs import MAX_EPISODES, JobError, exact_p, paired, parse_spec, summary


@pytest.fixture
def live(tmp_path):
    policy = tmp_path / "policy.py"
    policy.write_text("def act(obs):\n    raise ValueError('no idea')\n")
    server = Live(scenes_dir="scenes", models_dir=tmp_path / "models", policy_file=PolicyFile(policy))
    yield server
    server.close()


def wait(live, jid, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        status, view = live.call("GET", f"/api/eval/{jid}")
        assert status == 200
        if view["status"] != "running":
            return view
        time.sleep(0.05)
    raise AssertionError("the job did not finish")


def rows(outcomes, start=0):
    return [{"seed": start + i, "outcome": o, "steps": 10 * (i + 1), "min_clearance": 0.5 + i, "return": 0.0} for i, o in enumerate(outcomes)]


# ---------------------------------------------------------------- specs and statistics


@pytest.mark.parametrize(
    "body, needle",
    [
        ([], "JSON object"),
        ({}, "models"),
        ({"models": []}, "models"),
        ({"models": ["a", "a"]}, "distinct"),
        ({"models": ["a", "b", "c", "d", "e"]}, "models"),
        ({"models": ["a"], "episodes": MAX_EPISODES + 1}, "episodes"),
        ({"models": ["a"], "episodes": 0}, "episodes"),
        ({"models": ["a"], "episodes": True}, "episodes"),
        ({"models": ["a"], "traffic_level": 4}, "traffic_level"),
        ({"models": ["a"], "scene": "file:corridor", "traffic_level": 1}, "junction only"),
        ({"models": ["a"], "seed_start": 2**31 - 5, "episodes": 10}, "seed_start"),
        ({"models": ["a"], "world": "HRP"}, "world"),
        ({"models": ["a"], "extra": 1}, "extra"),
    ],
)
def test_bad_specs(body, needle):
    with pytest.raises(JobError, match=needle):
        parse_spec(body)


def test_a_good_spec():
    spec = parse_spec({"models": ["oracle", "zero"], "traffic_level": 2, "episodes": 5, "seed_start": 100, "world": "E"})
    assert spec.models == ("oracle", "zero") and list(spec.seeds) == [100, 101, 102, 103, 104]
    assert parse_spec({"models": ["x"]}).traffic_level is None


def test_summary():
    s = summary(rows(["success", "collision", "timeout", "success"]))
    assert s["episodes"] == 4 and s["successes"] == 2 and s["success_rate"] == 0.5
    assert s["collision_rate"] == 0.25 and s["timeout_rate"] == 0.25 and s["error_rate"] == 0.0
    assert s["mean_steps"] == 25 and s["min_clearance"] == 0.5
    lo, hi = s["success_ci"]
    assert 0.1 < lo < 0.5 < hi < 0.9
    assert summary([]) == {"episodes": 0}


def test_paired_with_known_answers():
    a = rows(["success", "success", "timeout", "collision", "success"])
    b = rows(["success", "timeout", "success", "success", "success"])
    out = paired("A", a, "B", b)
    assert out["seeds"] == 5 and out["pairs"][1] == {"seed": 1, "a": "success", "b": "timeout"}
    assert (out["both"], out["only_a"], out["only_b"], out["neither"]) == (2, 1, 2, 0)
    assert out["diff"] == pytest.approx(0.2)
    assert out["p_b_better"] == pytest.approx(permutation_p([1, 1, 0, 0, 1], [1, 0, 1, 1, 1]))
    lo, hi = out["diff_ci"]
    assert lo < 0.2 < hi
    # B always succeeds where A always fails: the smallest p of all, and no doubt about the difference.
    out = paired("A", rows(["timeout"] * 5), "B", rows(["success"] * 5))
    assert out["p_b_better"] == pytest.approx(1 / math.comb(10, 5)) and out["diff"] == 1.0 and out["diff_ci"] == [1.0, 1.0]
    out = paired("A", rows(["success"] * 5), "B", rows(["timeout"] * 5))
    assert out["p_b_better"] == 1.0 and out["diff"] == -1.0
    # Only seeds both finished are paired.
    out = paired("A", rows(["success"] * 3), "B", rows(["success"] * 2))
    assert out["seeds"] == 2 and out["only_a"] == 0
    assert paired("A", [], "B", rows(["success"])) == {"a": "A", "b": "B", "seeds": 0, "pairs": []}


def test_exact_p_matches_the_permutation_test_and_scales():
    rng = np.random.default_rng(0)
    for n in range(1, 8):
        for _ in range(3):
            a, b = rng.integers(0, 2, n).tolist(), rng.integers(0, 2, n).tolist()
            ones = sum(a) + sum(b)
            # The closed form, written out independently of the code under test.
            tail = sum(math.comb(ones, k) * math.comb(2 * n - ones, n - k) for k in range(sum(b), min(n, ones) + 1)) / math.comb(2 * n, n)
            assert exact_p(a, b) == pytest.approx(permutation_p(a, b)) == pytest.approx(tail)
    assert exact_p([0] * 100, [1] * 100) == pytest.approx(1 / math.comb(200, 100))
    assert exact_p([1, 0] * 50, [1, 0] * 50) > 0.5


# ---------------------------------------------------------------- jobs over HTTP


def test_a_job_runs_models_on_the_same_seeds(live):
    body = {"models": ["oracle", "zero"], "traffic_level": 0, "episodes": 3, "seed_start": 10}
    status, view = live.call("POST", "/api/eval", body)
    assert status == 202 and view["progress"]["total"] == 6
    view = wait(live, view["id"])
    assert view["status"] == "done" and view["progress"]["done"] == 6
    oracle, zero = view["results"]["oracle"], view["results"]["zero"]
    assert oracle["success_rate"] == 1.0 and oracle["success_ci"][0] > 0.4
    assert zero["timeout_rate"] == 1.0 and zero["mean_steps"] == 1200
    seeds = {m: [r["seed"] for r in view["episodes"][m]] for m in ("oracle", "zero")}
    assert seeds["oracle"] == seeds["zero"] == [10, 11, 12]
    (comparison,) = view["comparisons"]
    assert (comparison["a"], comparison["b"], comparison["only_a"], comparison["diff"]) == ("oracle", "zero", 3, -1.0)
    assert comparison["p_b_better"] == 1.0


def test_one_job_at_a_time_and_cancel(live):
    status, first = live.call("POST", "/api/eval", {"models": ["zero"], "traffic_level": 0, "episodes": 50})
    assert status == 202
    status, body = live.call("POST", "/api/eval", {"models": ["oracle"], "episodes": 1})
    assert status == 409 and "another evaluation job" in body["error"]
    status, view = live.call("POST", f"/api/eval/{first['id']}/cancel")
    assert status == 200
    view = wait(live, first["id"])
    assert view["status"] == "cancelled" and view["progress"]["done"] < 50
    assert live.call("POST", "/api/eval", {"models": ["oracle"], "traffic_level": 0, "episodes": 1})[0] == 202


def test_job_errors(live, tmp_path):
    assert live.call("POST", "/api/eval", {"models": ["oracle"], "episodes": MAX_EPISODES + 1})[0] == 400
    status, body = live.call("POST", "/api/eval", {"models": ["nope"]})
    assert status == 404 and "unknown id" in body["error"]
    status, body = live.call("POST", "/api/eval", {"models": ["oracle"], "scene": "file:corridor"})
    assert status == 400 and "ego_route" in body["error"]
    assert live.call("POST", "/api/eval", {"models": ["zero"], "scene": "file:nope"})[0] == 400
    assert live.call("GET", "/api/eval/0123456789abcdef")[0] == 404
    assert live.call("GET", "/api/eval")[0] == 405
    assert live.call("GET", "/api/eval/0123456789abcdef/cancel")[0] == 405
    assert live.call("GET", "/api/eval/xyz")[0] == 404


def test_a_failing_model_is_an_error_outcome_not_a_failed_job(live):
    status, view = live.call("POST", "/api/eval", {"models": ["policy-file"], "traffic_level": 0, "episodes": 2})
    view = wait(live, view["id"])
    assert view["status"] == "done" and view["results"]["policy-file"]["error_rate"] == 1.0
    assert "ValueError: no idea" in view["episodes"]["policy-file"][0]["error"]


def test_scenes_and_worlds(live):
    status, view = live.call("POST", "/api/eval", {"models": ["zero", "random"], "scene": "file:corridor", "episodes": 2, "world": "R"})
    assert status == 202
    view = wait(live, view["id"])
    assert view["status"] == "done", view["error"]
    assert all(r["outcome"] in ("timeout", "collision", "success") for r in view["episodes"]["random"])


def test_replay_is_deterministic_and_matches_the_job(live):
    status, view = live.call("POST", "/api/eval", {"models": ["oracle", "random"], "traffic_level": 1, "episodes": 2, "seed_start": 40})
    view = wait(live, view["id"])
    jid = view["id"]
    for model in ("oracle", "random"):
        for row in view["episodes"][model]:
            status, ep = live.call("GET", f"/api/eval/{jid}/episode?model={model}&seed={row['seed']}")
            assert status == 200
            assert {k: ep[k] for k in row} == row
            assert len(ep["trace"]["frames"]) == row["steps"] + 1 and ep["scene"]["overlays"]["route"]
    first = live.call("GET", f"/api/eval/{jid}/episode?model=random&seed=41")[1]
    again = live.call("GET", f"/api/eval/{jid}/episode?model=random&seed=41")[1]
    assert first["trace"] == again["trace"]


@pytest.mark.parametrize(
    "query, status",
    [("model=zero&seed=40", 404), ("model=oracle&seed=39", 400), ("model=oracle", 400), ("seed=40", 400),
     ("model=oracle&seed=-1", 400), ("model=oracle&seed=40&x=1", 400)],
)
def test_bad_replay_requests(live, query, status):
    _, view = live.call("POST", "/api/eval", {"models": ["oracle"], "traffic_level": 0, "episodes": 1, "seed_start": 40})
    wait(live, view["id"])
    assert live.call("GET", f"/api/eval/{view['id']}/episode?{query}")[0] == status
