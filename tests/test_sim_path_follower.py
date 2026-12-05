"""``PathFollower`` on a straight route, a curve and a blocked route, in ``CarSceneEnv``."""

import math

import numpy as np
import pytest

from synthax.scene import Bounds, EgoSpec, Goal, Obstacle, PathSpec, Scene, VehicleSpec
from synthax.sim.actors.traffic import Track
from synthax.sim.car_env import CarSceneEnv, junction_config
from synthax.sim.path_follower import SCAN_ANGLES, STOP_GAP, EgoPathFollower, PathFollower
from synthax.sim.vehicles.car import HALF_EXTENTS

STRAIGHT = ((-4.0, 0.0), (4.0, 0.0))
CURVE = tuple((-4.0 + 3.0 * math.sin(t), -3.0 + 3.0 * (1.0 - math.cos(t))) for t in np.linspace(0.0, math.pi / 2, 12))


def scene(route, obstacles=()):
    (x0, y0), (x1, y1) = route[0], route[1]
    gx, gy = route[-1]
    return Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(VehicleSpec("car"), (x0, y0, math.atan2(y1 - y0, x1 - x0)), Goal((gx, gy), 0.3)),
        obstacles=tuple(obstacles),
        paths=(PathSpec(id="ego_route", kind="route", points=tuple(route), width=0.5),),
    )


def drive(sc, steps=600):
    """Rows (x, y) per step, the last info and the driver's statuses."""
    env = CarSceneEnv(sc, junction_config())
    try:
        env.reset(seed=0)
        driver = EgoPathFollower(env)
        rows, statuses, info = [], [], {}
        for _ in range(steps):
            _, _, terminated, truncated, info = env.step(driver(None))
            pose = env.world.pose("ego")
            rows.append((pose.x, pose.y))
            statuses.append(driver.status)
            if terminated or truncated:
                break
    finally:
        env.close()
    return np.array(rows), info, statuses


def cross_track(rows, route):
    track = Track(route)
    return max(track.project(x, y)[1] for x, y in rows)


def test_straight_route_reaches_the_goal_on_the_line():
    rows, info, _ = drive(scene(STRAIGHT))
    assert info["success"] and not info["collided"]
    assert cross_track(rows, STRAIGHT) < 0.05


def test_curve_reaches_the_goal_close_to_the_route():
    rows, info, statuses = drive(scene(CURVE))
    assert info["success"] and not info["collided"]
    assert cross_track(rows, CURVE) < 0.15


def test_blocked_route_stops_short_of_the_obstacle():
    block = Obstacle(id="block", shape="box", center=(1.0, 0.0), half_extents=(0.2, 0.5))
    rows, info, statuses = drive(scene(STRAIGHT, [block]), steps=450)
    assert not info["collided"] and not info["success"]
    gap = (1.0 - 0.2) - (rows[-1][0] + HALF_EXTENTS[0])
    assert 0.0 < gap < STOP_GAP + 0.15
    assert statuses[-1] == "stopped, the route is blocked"
    assert "slowing for an obstacle ahead" in statuses


def test_same_inputs_give_the_same_trajectory():
    a, _, _ = drive(scene(CURVE), steps=200)
    b, _, _ = drive(scene(CURVE), steps=200)
    assert np.array_equal(a, b)


def test_status_and_command_without_a_world():
    follower = PathFollower(STRAIGHT, speed=1.0)
    none = np.full(len(SCAN_ANGLES), np.inf)
    steer, throttle = follower.command(-4.0, 0.0, 0.0, none, SCAN_ANGLES)
    assert steer == pytest.approx(0.0, abs=1e-9) and throttle > 0.0
    assert follower.status == "following the route"
    near = none.copy()
    near[len(near) // 2] = 0.5  # straight ahead, 0.25 m from the bumper
    follower.command(-4.0, 0.0, 0.0, near, SCAN_ANGLES)
    assert follower.status == "stopped, the route is blocked"
    follower.reset()  # progress is searched near its last value; a new episode starts anywhere
    follower.command(4.0, 0.0, 0.0, none, SCAN_ANGLES)
    assert follower.status == "arrived"


@pytest.mark.parametrize("route, speed", [(((0.0, 0.0),), 1.0), (STRAIGHT, 0.0), (STRAIGHT, 2.0), (((0, 0), (math.nan, 1)), 1.0)])
def test_bad_arguments_are_refused(route, speed):
    with pytest.raises(ValueError):
        PathFollower(route, speed)
