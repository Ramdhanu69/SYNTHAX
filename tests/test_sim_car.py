"""The car vehicle: steering, speed limits, no reverse, mass and grip effects, stability."""

import itertools
import math

import numpy as np
import pybullet as p
import pytest

from synthax.randomization import default_registry
from synthax.scene import Bounds, EgoSpec, Goal, Scene, VehicleSpec
from synthax.sim import SceneWorld
from synthax.sim.vehicles import CarVehicle, make_vehicle
from synthax.sim.vehicles.car import ACCEL, MAX_STEER, TOP_SPEED, WHEELBASE

HZ = 240
SCENE = Scene(
    bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
    ego=EgoSpec(VehicleSpec("car"), (-3.0, 0.0, 0.0), Goal((4.0, 0.0), 0.4)),
)


def drive(command, seconds, **params):
    """Rows of (t, x, y, yaw, forward speed, tilt in rad) after every physics step."""
    rows = []
    with SceneWorld() as sw:
        sw.load(SCENE, **params)
        for k in range(round(seconds * HZ)):
            t = k / HZ
            sw.actuate("ego", command(t))
            sw.step()
            x, y, yaw = sw.snapshot()["ego"]
            roll, pitch, _ = p.getEulerFromQuaternion(
                p.getBasePositionAndOrientation(sw.ego.body, physicsClientId=sw.client_id)[1]
            )
            rows.append((t, x, y, yaw, sw.velocity("ego")[0], max(abs(roll), abs(pitch))))
    return np.array(rows)


def turn_radius(rows, start, end):
    """Path length divided by heading change between two times."""
    seg = rows[round(start * HZ) : round(end * HZ)]
    length = np.sum(np.hypot(np.diff(seg[:, 1]), np.diff(seg[:, 2])))
    return length / np.sum(np.abs(np.diff(np.unwrap(seg[:, 3]))))


def test_registered_with_its_parameters():
    car = make_vehicle(VehicleSpec("car", {"mass": 2.0}), lateral_friction=0.5)
    assert isinstance(car, CarVehicle) and car.action_dim == 2
    assert (car.params.mass, car.params.lateral_friction, car.params.speed_scale) == (2.0, 0.5, 1.0)
    with pytest.raises(ValueError, match="unknown parameter 'wheels'"):
        make_vehicle(VehicleSpec("car", {"wheels": 4}))
    with pytest.raises(ValueError, match="speed_scale"):
        make_vehicle(VehicleSpec("car", {"speed_scale": 0.0}))


def test_full_steer_turning_radius_matches_the_kinematic_radius():
    # Up to 0.5 m/s, then full steer at a held target speed.
    rows = drive(lambda t: (0.0, 1.0) if t < 0.25 else (1.0, 0.0), 3.0)
    assert turn_radius(rows, 1.0, 3.0) == pytest.approx(WHEELBASE / math.tan(MAX_STEER), rel=0.15)


def test_reaches_ninety_percent_of_top_speed_in_time():
    rows = drive(lambda t: (0.0, 1.0), 2.0)
    t90 = rows[np.argmax(rows[:, 4] >= 0.9 * TOP_SPEED), 0]
    # The target reaches 90% at 0.9 * TOP_SPEED / ACCEL; allow the tyre force lag.
    assert 0.9 * TOP_SPEED / ACCEL < t90 < 0.9 * TOP_SPEED / ACCEL + 0.3
    assert rows[:, 4].max() <= TOP_SPEED + 1e-6


def test_no_reverse_and_braking_stops_the_car():
    rows = drive(lambda t: (0.0, -1.0), 1.0)
    assert rows[:, 4].min() > -1e-3 and abs(rows[-1, 1] - (-3.0)) < 1e-3
    rows = drive(lambda t: (0.0, 1.0) if t < 0.5 else (0.0, -1.0), 1.5)
    assert abs(rows[-1, 4]) < 1e-3


def test_heavier_car_accelerates_more_slowly():
    light = drive(lambda t: (0.0, 1.0), 0.5)[-1, 4]
    heavy = drive(lambda t: (0.0, 1.0), 0.5, mass=5.0)[-1, 4]
    assert heavy < 0.7 * light


def test_low_grip_understeers():
    # Straight up to top speed, then full steer.
    command = lambda t: (0.0, 1.0) if t < 2.0 else (1.0, 0.0)  # noqa: E731
    grippy = turn_radius(drive(command, 3.0), 2.2, 3.0)
    slippery = turn_radius(drive(command, 3.0, lateral_friction=0.1), 2.2, 3.0)
    assert slippery > 1.15 * grippy


def _corners():
    specs = {s.name: s for s in default_registry()}
    nominal_radius = specs["wheel_radius"].nominal
    for lo_hi in (lambda s: (s.low, s.high), lambda s: (s.hard_min, s.hard_max)):
        for mass, friction, radius in itertools.product(
            lo_hi(specs["mass"]), lo_hi(specs["lateral_friction"]), lo_hi(specs["wheel_radius"])
        ):
            yield {"mass": mass, "lateral_friction": friction, "speed_scale": radius / nominal_radius}


@pytest.mark.parametrize("params", list(_corners()))
def test_stable_at_the_corners_of_the_parameter_ranges(params):
    # Full throttle with the steering swapping side every second.
    rows = drive(lambda t: (1.0 if int(t) % 2 == 0 else -1.0, 1.0), 4.0, **params)
    assert np.isfinite(rows).all()
    assert np.abs(rows[:, 1:3]).max() < 5.0
    assert np.degrees(rows[:, 5].max()) < 1.0
