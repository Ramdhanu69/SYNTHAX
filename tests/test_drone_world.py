"""The drone world: hover, fall, climb, roll, collisions, rays and determinism."""

import numpy as np

from synthax.drone.world import ARENA, FLOOR, HOVER_THRUST, REST_Z, Box3, DroneWorld

SIZE = (10.0, 6.0, 4.0)
PILLAR = Box3("p0", "pillar", (5.0, 3.0), (0.3, 0.3), 0.0, 3.0)


def _world(start=(2.0, 3.0, 1.5, 0.0), boxes=(PILLAR,)):
    world = DroneWorld()
    world.load(SIZE, boxes, start)
    return world


def _fly(world, action, steps):
    for _ in range(steps):
        world.step(action)
    return world.state()


def test_hovers_with_the_hover_thrust():
    with _world() as world:
        s = _fly(world, (HOVER_THRUST, 0.0, 0.0, 0.0), 60)
        assert abs(s.position[2] - 1.5) < 0.01
        assert np.allclose(s.position[:2], (2.0, 3.0), atol=1e-3)
        assert world.collision() is None


def test_falls_with_zero_thrust_and_climbs_with_more():
    with _world() as world:
        assert _fly(world, (-1.0, 0.0, 0.0, 0.0), 10).position[2] < 1.5 - 0.3
    with _world() as world:
        s = _fly(world, (0.3, 0.0, 0.0, 0.0), 20)
        assert s.position[2] > 1.5 + 0.3 and s.velocity[2] > 0.5


def test_rate_inputs_turn_the_body_and_move_it_sideways():
    with _world() as world:
        s = _fly(world, (HOVER_THRUST, 0.25, 0.0, 0.0), 6)
        assert 0.14 < s.attitude[0] < 0.2  # 1 rad/s for 0.2 s, less the rate loop's 0.04 s lag
        assert abs(s.attitude[1]) < 1e-6 and s.position[1] < 3.0  # positive roll pushes towards -y
    with _world() as world:
        s = _fly(world, (HOVER_THRUST, 0.0, 0.0, 0.5), 15)
        assert 0.44 < s.attitude[2] < 0.5 and abs(s.rates[2] - 1.0) < 0.05


def test_a_large_input_settles_to_a_bounded_rate():
    with _world() as world:
        s = _fly(world, (HOVER_THRUST, 1.0, 0.0, 0.0), 6)
        assert abs(s.rates[0] - 4.0) < 0.2


def test_resting_on_the_floor_is_no_crash_but_falling_onto_it_is():
    with _world(start=(2.0, 3.0, REST_Z, 0.0)) as world:
        _fly(world, (-1.0, 0.0, 0.0, 0.0), 10)
        assert FLOOR in world.contacts() and world.collision() is None
        _fly(world, (0.5, 0.0, 0.0, 0.0), 15)
        assert world.airborne
        s = None
        for _ in range(60):
            s = _fly(world, (-1.0, 0.0, 0.0, 0.0), 1)
            if world.collision():
                break
        assert world.collision() == FLOOR and s.position[2] < 0.2


def test_flying_into_a_pillar_or_the_ceiling_is_a_crash():
    with _world(start=(4.2, 3.0, 1.5, 0.0)) as world:
        for _ in range(60):
            world.step((HOVER_THRUST, 0.0, 0.25, 0.0) if world.state().attitude[1] < 0.3 else (0.05, 0, 0, 0))
            if world.collision():
                break
        assert world.collision() == "p0"
    with _world() as world:
        for _ in range(60):
            world.step((0.6, 0.0, 0.0, 0.0))
            if world.collision():
                break
        assert world.collision() == ARENA


def test_rays_measure_the_distance_to_the_pillar_and_walls():
    with _world() as world:
        d = world.raycast(np.array([[1.0, 0, 0], [-1.0, 0, 0], [0, 0, 1.0], [0, 0, -1.0]]), 5.0)
        assert np.allclose(d, [2.7, 2.0, 2.5, 1.5], atol=1e-3)


def test_same_inputs_give_the_same_trajectory():
    def run():
        with _world() as world:
            out = []
            for i in range(40):
                world.step((0.1 * np.sin(i / 3), 0.2 * np.cos(i / 5), 0.1, -0.2))
                out.append(world.state().position)
            return out

    assert run() == run()
