"""Seeded parking lot scenario generator with N parked cars and one free bay."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..schema import ActorSpec, Behavior, Bounds, EgoSpec, Goal, PathSpec, Scene, VehicleSpec

BAY_WIDTH = 1.2
BAY_Y = 1.7
AISLE_Y = -0.6
GOAL_RADIUS = 0.45


@dataclass(frozen=True)
class ParkingLotConfig:
    num_parked: int = 5
    bay_width: float = BAY_WIDTH
    vehicle_type: str = "car"

    def __post_init__(self) -> None:
        if self.num_parked < 1:
            raise ValueError("num_parked must be at least 1")
        if self.bay_width <= 0.6:
            raise ValueError("bay_width must be greater than 0.6")


def generate_parking_lot(seed: int = 0, config: ParkingLotConfig | None = None) -> Scene:
    """Generate a seeded parking lot with ``num_parked`` cars and one free bay."""
    cfg = config or ParkingLotConfig()
    rng = np.random.default_rng(seed)

    total_bays = cfg.num_parked + 1
    free_index = int(rng.integers(0, total_bays))
    half_w = max(5.0, (total_bays * cfg.bay_width) / 2.0 + 1.5)
    start_x = -((total_bays - 1) * cfg.bay_width) / 2.0

    bay_xs = [round(start_x + i * cfg.bay_width, 4) for i in range(total_bays)]
    free_x = bay_xs[free_index]

    actors: list[ActorSpec] = []
    car_idx = 0
    for i, bx in enumerate(bay_xs):
        if i == free_index:
            continue
        jx = float(rng.uniform(-0.05, 0.05))
        jy = float(rng.uniform(-0.08, 0.08))
        base_yaw = float(np.pi / 2.0) if rng.random() < 0.5 else float(-np.pi / 2.0)
        jyaw = float(rng.uniform(-0.05, 0.05))
        actors.append(
            ActorSpec(
                id=f"parked_{car_idx}",
                vehicle=VehicleSpec(type=cfg.vehicle_type),
                pose=(round(bx + jx, 4), round(BAY_Y + jy, 4), round(base_yaw + jyaw, 4)),
                behavior=Behavior(type="stationary"),
            )
        )
        car_idx += 1

    ego_x = round(-half_w + 1.1, 4)
    bounds = Bounds(min=(-round(half_w, 4), -3.0), max=(round(half_w, 4), 3.0), walls=True)
    ego = EgoSpec(
        vehicle=VehicleSpec(type=cfg.vehicle_type),
        pose=(ego_x, AISLE_Y, 0.0),
        goal=Goal(position=(free_x, BAY_Y), radius=GOAL_RADIUS),
    )

    paths = (
        PathSpec(
            id="aisle_lane",
            kind="lane",
            points=((round(-half_w + 0.5, 4), AISLE_Y), (round(half_w - 0.5, 4), AISLE_Y)),
            width=1.4,
        ),
        PathSpec(
            id="ego_route",
            kind="route",
            points=((ego_x, AISLE_Y), (free_x, AISLE_Y), (free_x, BAY_Y)),
            width=0.9,
        ),
    )

    return Scene(
        name=f"parking_lot_{seed}",
        description=f"Seeded parking lot with {cfg.num_parked} parked cars and 1 free bay.",
        bounds=bounds,
        obstacles=(),
        ego=ego,
        actors=tuple(actors),
        paths=paths,
        metadata={
            "seed": int(seed),
            "num_parked": cfg.num_parked,
            "total_bays": total_bays,
            "free_bay_index": free_index,
            "free_bay_x": free_x,
        },
    )
