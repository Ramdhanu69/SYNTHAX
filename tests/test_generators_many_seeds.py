"""Every scene generator over seeds 0 to 49: valid scenes, stable hashes, no two seeds alike."""

import pytest

from synthax.drone import scenes as drone
from synthax.scene.io import scene_hash, validate_scene
from synthax.scene.scenarios.junction import generate_junction
from synthax.scene.scenarios.lane_change import generate_lane_change
from synthax.scene.scenarios.parking_lot import generate_parking_lot

SEEDS = range(50)


def checked_car_hash(scene):
    validate_scene(scene)
    return scene_hash(scene)


def checked_drone_hash(scene):
    drone.validate(scene)
    return drone.scene_hash(scene)


GENERATORS = {
    **{
        f"junction_level_{level}": (lambda seed, level=level: generate_junction(seed, level), checked_car_hash)
        for level in range(4)
    },
    "parking_lot": (generate_parking_lot, checked_car_hash),
    "lane_change": (generate_lane_change, checked_car_hash),
    **{name: (lambda seed, name=name: drone.make_scene(name, seed), checked_drone_hash) for name in drone.SCENES},
}


def test_the_drone_generators_are_the_expected_ones():
    assert set(drone.SCENES) == {"field_easy", "field_dense", "tunnel"}


@pytest.mark.parametrize("name", sorted(GENERATORS))
def test_fifty_seeds(name):
    make, checked_hash = GENERATORS[name]
    hashes = []
    for seed in SEEDS:
        first = checked_hash(make(seed))
        assert checked_hash(make(seed)) == first, f"{name} seed {seed} is not repeatable"
        hashes.append(first)
    assert len(set(hashes)) == len(hashes), f"{name}: two seeds gave the same scene"
