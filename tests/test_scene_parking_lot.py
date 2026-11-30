import math
from collections import deque

from synthax.scene import scene_hash, validate_scene
from synthax.scene.scenarios.parking_lot import ParkingLotConfig, generate_parking_lot


def test_parking_lot_determinism():
    a = generate_parking_lot(seed=17)
    b = generate_parking_lot(seed=17)
    c = generate_parking_lot(seed=18)

    assert scene_hash(a) == scene_hash(b)
    assert scene_hash(a) != scene_hash(c)


def test_parking_lot_validity_and_count():
    for seed in (0, 1, 7, 42):
        scene = generate_parking_lot(seed=seed, config=ParkingLotConfig(num_parked=6))
        validate_scene(scene)
        assert len(scene.actors) == 6
        assert scene.metadata["total_bays"] == 7


def test_parking_lot_free_bay_is_reachable():
    scene = generate_parking_lot(seed=5, config=ParkingLotConfig(num_parked=5))
    gx, gy = scene.ego.goal.position

    # No parked car overlaps the free bay or the aisle.
    for actor in scene.actors:
        ax, ay, _ = actor.pose
        assert math.hypot(ax - gx, ay - gy) >= 0.9
        assert abs(ay - scene.ego.pose[1]) >= 1.5

    # Grid BFS from ego start to goal avoiding static obstacles and parked cars.
    (x0, y0), (x1, y1) = scene.bounds.min, scene.bounds.max
    step = 0.25
    nx = int((x1 - x0) / step)
    ny = int((y1 - y0) / step)

    def to_cell(x: float, y: float) -> tuple[int, int]:
        return (
            max(0, min(nx - 1, int((x - x0) / step))),
            max(0, min(ny - 1, int((y - y0) / step))),
        )

    def blocked(ix: int, iy: int) -> bool:
        wx = x0 + (ix + 0.5) * step
        wy = y0 + (iy + 0.5) * step
        for obs in scene.static_obstacles():
            if obs.contains(wx, wy):
                return True
        for actor in scene.actors:
            if math.hypot(wx - actor.pose[0], wy - actor.pose[1]) < 0.45:
                return True
        return False

    start = to_cell(scene.ego.pose[0], scene.ego.pose[1])
    goal = to_cell(gx, gy)
    queue = deque([start])
    seen = {start}
    reached = False
    while queue:
        cx, cy = queue.popleft()
        if (cx, cy) == goal:
            reached = True
            break
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx_i, ny_i = cx + dx, cy + dy
            if 0 <= nx_i < nx and 0 <= ny_i < ny and (nx_i, ny_i) not in seen and not blocked(nx_i, ny_i):
                seen.add((nx_i, ny_i))
                queue.append((nx_i, ny_i))

    assert reached
