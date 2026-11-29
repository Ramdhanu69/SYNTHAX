"""Driver status texts in frames."""

from itertools import groupby

from synthax.server.drivers import make_driver
from synthax.server.frames import make_frame
from synthax.server.session import JunctionSpec, SimSession


def statuses(level_seed, traffic_level):
    s = SimSession(JunctionSpec(level_seed, traffic_level), seed=level_seed, driver=make_driver("oracle"), driver_name="oracle")
    seen = [make_frame(s)["driver_status"]]
    while not s.done:
        s.step(1)
        seen.append(make_frame(s)["driver_status"])
    success = s.info["success"]
    s.close()
    return [k for k, _ in groupby(seen)], success


def test_oracle_runs_through_its_phases_in_order():
    # Level seed 40001 at traffic level 2 waits at the line (docs/junction.md: 45 of 100 wait).
    order = ["approaching", "stopped at the line, yielding to cross traffic", "going", "clearing the junction", "going", "arrived"]
    for level_seed in range(40000, 40010):
        seq, success = statuses(level_seed, 2)
        assert success
        assert seq[0] == "approaching" and seq[-1] == "arrived" and "clearing the junction" in seq
        rest = iter(order)
        assert all(text in rest for text in seq), seq  # a subsequence of the phase order
        if "stopped at the line, yielding to cross traffic" in seq:
            return
    raise AssertionError("no episode waited at the line in seeds 40000 to 40009")


def test_other_drivers_have_no_status():
    s = SimSession(JunctionSpec(40000, 1), seed=0)
    s.step(5)
    assert make_frame(s)["driver_status"] == ""
    s.close()
