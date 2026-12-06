"""The drone autopilot flies to the goal without collision on an empty arena, obstacle fields and tunnels."""

import dataclasses

import numpy as np
import pytest

from synthax.drone.autopilot import ARRIVED, NO_ROUTE, TAKING_OFF, Autopilot, astar
from synthax.drone.scenes import make_scene
from synthax.drone.world import Box3, DroneWorld

MAX_STEPS = 1200


def _scene(name, seed):
    if name == "empty":
        return dataclasses.replace(make_scene("field_easy", seed), boxes=())
    return make_scene(name, seed)


def _fly(world, scene):
    pilot = Autopilot(scene)
    world.load(scene.size, scene.boxes, scene.start)
    statuses = []
    for _ in range(MAX_STEPS):
        action = pilot.act(world.state())
        statuses.append(pilot.status)
        if pilot.status in (ARRIVED, NO_ROUTE):
            break
        world.step(action)
        if world.collision():
            return f"crashed into {world.collision()}", statuses
    return {ARRIVED: "arrived", NO_ROUTE: NO_ROUTE}.get(pilot.status, "timeout"), statuses


@pytest.mark.parametrize("name", ["empty", "field_dense", "tunnel"])
def test_reaches_the_goal_for_seeds_0_to_19(name):
    results = {}
    with DroneWorld() as world:
        for seed in range(20):
            results[seed], statuses = _fly(world, _scene(name, seed))
            assert statuses[0] == TAKING_OFF
    wins = sum(r == "arrived" for r in results.values())
    failures = {s: r for s, r in results.items() if r != "arrived"}
    assert wins == 20, f"{name}: success {wins}/20 = {wins / 20:.0%}; failures {failures}"


def test_reports_the_flight_stages_in_order():
    with DroneWorld() as world:
        result, statuses = _fly(world, make_scene("tunnel", 3))
    assert result == "arrived"
    order = list(dict.fromkeys(statuses))
    assert order[0] == "taking off" and order[-2:] == ["landing", "arrived"]
    assert {"flying to the goal", "slowing for a gap"} <= set(order)


def test_slows_in_gaps_and_corners_and_stops_at_the_goal():
    pilot = Autopilot(make_scene("tunnel", 3))
    assert pilot.speeds[-1] == 0.0 and pilot.speeds.max() <= 1.5
    assert pilot.speeds[pilot.gaps].max() <= 0.6 + 1e-9
    assert np.allclose(pilot.path[0], pilot.scene.start[:3]) and np.allclose(pilot.path[-1], pilot.scene.goal)


def test_same_scene_same_inputs():
    def run():
        with DroneWorld() as world:
            scene = make_scene("field_easy", 4)
            pilot = Autopilot(scene)
            world.load(scene.size, scene.boxes, scene.start)
            out = []
            for _ in range(100):
                out.append(pilot.act(world.state()).tolist())
                world.step(out[-1])
            return out

    assert run() == run()


def test_a_walled_off_goal_has_no_route_and_the_drone_holds():
    scene = make_scene("field_easy", 0)
    wall = Box3("block", "wall", (12.0, 4.0), (0.2, 4.0), 0.0, 3.0)
    pilot = Autopilot(dataclasses.replace(scene, boxes=(wall,)))
    assert pilot.status == NO_ROUTE and len(pilot.path) == 0
    with DroneWorld() as world:
        world.load(scene.size, (wall,), scene.start)
        for _ in range(30):
            world.step(pilot.act(world.state()))
        assert world.collision() is None and pilot.status == NO_ROUTE


def test_astar_finds_the_way_round_a_block():
    blocked = np.zeros((10, 10, 3), dtype=bool)
    blocked[5, :8, :] = True
    path = astar(blocked, np.zeros_like(blocked), (0, 0, 1), (9, 0, 1))
    assert path[0] == (0, 0, 1) and path[-1] == (9, 0, 1)
    assert all(not blocked[c] for c in path) and any(c[1] >= 8 for c in path)
    walled = blocked.copy()
    walled[5] = True
    assert astar(walled, np.zeros_like(walled), (0, 0, 1), (9, 0, 1)) is None
