"""Seeded straight-road lane-change scenario with slower cars ahead and a free adjacent lane.

The slow cars follow their lane to the far end of the road (``waypoints``) and stop there,
keeping a gap to the car ahead.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..schema import ActorSpec, Behavior, Bounds, EgoSpec, Goal, PathSpec, Scene, VehicleSpec

GOAL_RADIUS = 0.45
FOLLOW_GAP = 0.3  # m kept by a slow car to the car ahead in its lane


@dataclass(frozen=True)
class LaneChangeConfig:
    road_length: float = 16.0
    lane_width: float = 1.1
    num_slow_cars: int = 2
    vehicle_type: str = "car"

    def __post_init__(self) -> None:
        if self.road_length < 10.0:
            raise ValueError("road_length must be at least 10.0")
        if self.lane_width <= 0.6:
            raise ValueError("lane_width must be greater than 0.6")
        if self.num_slow_cars < 1:
            raise ValueError("num_slow_cars must be at least 1")


def generate_lane_change(seed: int = 0, config: LaneChangeConfig | None = None) -> Scene:
    """Generate a straight two-lane road with slower cars ahead and a free adjacent lane."""
    cfg = config or LaneChangeConfig()
    rng = np.random.default_rng(seed)

    half_len = cfg.road_length / 2.0
    half_w = cfg.lane_width + 0.5
    lane_offset = cfg.lane_width / 2.0
    lane_end = round(half_len - 0.4, 4)

    # Seed chooses which lane starts with traffic and which adjacent lane is free.
    ego_lane_sign = -1.0 if rng.random() < 0.5 else 1.0
    ego_lane_y = round(ego_lane_sign * lane_offset, 4)
    free_lane_y = round(-ego_lane_sign * lane_offset, 4)

    ego_x = round(-half_len + 1.2, 4)
    goal_x = round(half_len - 1.2, 4)

    # Place slower cars ahead of ego in ego_lane_y, spaced out with seeded jitter.
    span = (goal_x - 2.0) - (ego_x + 2.5)
    step = span / max(cfg.num_slow_cars, 1)
    actors: list[ActorSpec] = []
    for i in range(cfg.num_slow_cars):
        base_x = ego_x + 2.5 + i * step
        jx = float(rng.uniform(-0.25, 0.25)) * min(1.0, step / 2.0)
        jy = float(rng.uniform(-0.04, 0.04))
        speed = float(rng.uniform(0.25, 0.55))
        x, y = round(base_x + jx, 4), round(ego_lane_y + jy, 4)
        actors.append(
            ActorSpec(
                id=f"slow_car_{i}",
                vehicle=VehicleSpec(type=cfg.vehicle_type),
                pose=(x, y, 0.0),
                behavior=Behavior(
                    type="waypoints",
                    points=((x, y), (lane_end, ego_lane_y)),
                    speed=round(speed, 4),
                    follow_gap=FOLLOW_GAP,
                ),
            )
        )

    bounds = Bounds(min=(-round(half_len, 4), -round(half_w, 4)), max=(round(half_len, 4), round(half_w, 4)), walls=True)
    ego = EgoSpec(
        vehicle=VehicleSpec(type=cfg.vehicle_type),
        pose=(ego_x, ego_lane_y, 0.0),
        goal=Goal(position=(goal_x, free_lane_y), radius=GOAL_RADIUS),
    )

    lane_start = round(-half_len + 0.4, 4)
    switch_x = round(ego_x + 1.8, 4)
    paths = (
        PathSpec(
            id="lane_bottom",
            kind="lane",
            points=((lane_start, round(-lane_offset, 4)), (lane_end, round(-lane_offset, 4))),
            width=cfg.lane_width,
        ),
        PathSpec(
            id="lane_top",
            kind="lane",
            points=((lane_start, round(lane_offset, 4)), (lane_end, round(lane_offset, 4))),
            width=cfg.lane_width,
        ),
        PathSpec(
            id="ego_route",
            kind="route",
            points=((ego_x, ego_lane_y), (switch_x, free_lane_y), (goal_x, free_lane_y)),
            width=0.9,
        ),
    )

    return Scene(
        name=f"lane_change_{seed}",
        description="Straight two-lane road with slower cars ahead and a free adjacent lane.",
        bounds=bounds,
        obstacles=(),
        ego=ego,
        actors=tuple(actors),
        paths=paths,
        metadata={
            "seed": int(seed),
            "ego_lane_y": ego_lane_y,
            "free_lane_y": free_lane_y,
            "num_slow_cars": cfg.num_slow_cars,
        },
    )
