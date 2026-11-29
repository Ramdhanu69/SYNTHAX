"""Detected objects in frames: relative state, closest approach and risk."""

import json
import math

import pytest

from synthax.scene.schema import Obstacle
from synthax.server.drivers import make_driver
from synthax.server.frames import DETECT_RANGE, detect_objects, make_frame, nearest_point
from synthax.server.session import JunctionSpec, SimSession


def one(ego, other):
    objects = detect_objects(ego, [other])
    assert len(objects) == 1
    return objects[0]


def test_head_on_is_high_risk():
    # Ego at the origin heading +x at 1 m/s; a car 3 m ahead coming back at 1 m/s.
    o = one((0.0, 0.0, 0.0, 1.0, 0.0), ("bot", "car", 3.0, 0.0, -1.0, 0.0))
    assert o["position"] == [3.0, 0.0] and o["velocity"] == [-2.0, 0.0]
    assert o["distance"] == 3.0 and o["tca"] == 1.5 and o["dca"] == 0.0
    assert o["risk"] == 2


def test_crossing_paths_meet():
    # Ego heading north (+y) at 1 m/s from (0, -2); a car from (2, 0) heading west at 1 m/s.
    o = one((0.0, -2.0, math.pi / 2, 0.0, 1.0), ("bot", "car", 2.0, 0.0, -1.0, 0.0))
    # Ego frame: x forward (north), y left (west): the car is 2 m ahead and 2 m to the right.
    assert o["position"] == pytest.approx([2.0, -2.0], abs=1e-4)
    assert o["velocity"] == pytest.approx([-1.0, 1.0], abs=1e-4)
    assert o["tca"] == pytest.approx(2.0, abs=1e-4) and o["dca"] == pytest.approx(0.0, abs=1e-4)
    assert o["risk"] == 2


def test_crossing_with_a_gap_is_caution():
    o = one((0.0, -2.0, math.pi / 2, 0.0, 1.0), ("bot", "car", 2.0, 0.7, -1.0, 0.0))
    assert 0.4 < o["dca"] < 0.6 and o["risk"] == 1


def test_receding_is_low_risk_and_closest_now():
    o = one((0.0, 0.0, 0.0, 0.5, 0.0), ("bot", "car", 2.0, 0.0, 1.0, 0.0))
    assert o["tca"] == 0.0 and o["dca"] == 2.0 and o["risk"] == 0


def test_close_and_still_is_danger_now():
    o = one((0.0, 0.0, 0.0, 0.0, 0.0), ("box", "obstacle", 0.3, 0.1, 0.0, 0.0))
    assert o["tca"] == 0.0 and o["risk"] == 2


def test_far_objects_are_dropped_and_the_rest_sorted():
    objects = detect_objects(
        (0.0, 0.0, 0.0, 0.0, 0.0),
        [("a", "car", 2.0, 0.0, 0, 0), ("far", "car", DETECT_RANGE + 1, 0.0, 0, 0), ("b", "pedestrian", 1.0, 0.0, 0, 0)],
    )
    assert [o["id"] for o in objects] == ["b", "a"]


def test_horizon_caps_the_closest_approach_time():
    o = one((0.0, 0.0, 0.0, 0.0, 0.0), ("slow", "car", 5.0, 0.0, -0.1, 0.0))
    assert o["tca"] == 5.0 and o["dca"] == pytest.approx(4.5)


def test_nearest_point_of_box_and_cylinder():
    box = Obstacle(id="b", shape="box", center=(1.0, 0.0), half_extents=(0.5, 0.5), yaw=0.0)
    assert nearest_point(box, -2.0, 0.2) == pytest.approx((0.5, 0.2))
    assert nearest_point(box, 1.1, 0.1) == pytest.approx((1.1, 0.1))
    turned = Obstacle(id="t", shape="box", center=(0.0, 0.0), half_extents=(1.0, 0.1), yaw=math.pi / 2)
    assert nearest_point(turned, 0.0, 3.0) == pytest.approx((0.0, 1.0))
    cyl = Obstacle(id="c", shape="cylinder", center=(0.0, 0.0), radius=0.5)
    assert nearest_point(cyl, 2.0, 0.0) == pytest.approx((0.5, 0.0))


def test_junction_frames_carry_the_traffic_as_objects():
    s = SimSession(JunctionSpec(level_seed=40000, traffic_level=2), seed=1, driver=make_driver("oracle"), driver_name="oracle")
    s.step(90)
    frame = make_frame(s)
    json.dumps(frame, allow_nan=False)
    actors = {v["id"] for v in frame["vehicles"] if v["kind"] == "actor" and v["active"]}
    ids = {o["id"] for o in frame["objects"]}
    assert ids and ids <= actors  # buildings and walls are map, not detections
    for o in frame["objects"]:
        assert o["kind"] == "car" and o["risk"] in (0, 1, 2)
        assert o["distance"] == pytest.approx(math.hypot(*o["position"]), abs=1e-3)
        assert o["dca"] <= o["distance"] + 1e-3
    s.close()
