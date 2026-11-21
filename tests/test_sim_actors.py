"""Actors: scripted behaviours, despawn, follow gap, policy actors, and actors in SceneEnv."""

import math
from dataclasses import replace

import numpy as np
import pytest

from synthax.env import EnvConfig
from synthax.eval import world_config
from synthax.scene import ActorSpec, Behavior, Bounds, EgoSpec, Goal, Obstacle, Scene, VehicleSpec
from synthax.sim import LevelSceneSource, SceneEnv
from synthax.sim.actors import WorldView, make_actor, register_policy
from synthax.sim.scene_world import EGO, SceneWorld

CONFIG = EnvConfig()
DIFFDRIVE = VehicleSpec("diffdrive")


def _scene(*actors, ego=(-4.0, 4.0, 0.0)):
    return Scene(
        bounds=Bounds(min=(-5.0, -5.0), max=(5.0, 5.0), walls=True),
        ego=EgoSpec(DIFFDRIVE, ego, Goal((4.0, 4.0), 0.4)),
        actors=tuple(actors),
    )


def _actor(aid, pose, behavior):
    return ActorSpec(aid, DIFFDRIVE, pose, behavior)


def _run(scene, steps):
    """Run the actors alone (the ego stands still) and return the world and every snapshot."""
    world = SceneWorld(timestep=1.0 / CONFIG.physics_hz)
    world.load(scene)
    rng = np.random.default_rng(0)
    actors = [make_actor(spec, CONFIG) for spec in scene.actors]
    for actor, spec in zip(actors, scene.actors):
        actor.reset(spec, rng)
    snapshots = [world.snapshot()]
    for k in range(steps):
        view = WorldView(world, k / CONFIG.control_hz)
        commands = {a.id: a.act(view) for a in actors if a.id not in world.despawned}
        for a in actors:
            if a.despawned and a.id not in world.despawned:
                world.despawn(a.id)
        for _ in range(CONFIG.substeps):
            for aid, command in commands.items():
                if aid not in world.despawned:
                    world.actuate(aid, command)
            world.step()
        snapshots.append(world.snapshot())
    return world, snapshots


def test_stationary_stays_put():
    world, snaps = _run(_scene(_actor("a", (0.0, 0.0, 0.3), Behavior("stationary"))), 90)
    x, y, yaw = snaps[-1]["a"]
    assert math.hypot(x, y) < 1e-3 and abs(yaw - 0.3) < 1e-3
    world.close()


def test_constant_velocity_holds_speed_after_its_delay():
    spec = _actor("a", (-3.0, 0.0, 0.0), Behavior("constant_velocity", speed=0.5, start_delay=0.5))
    world, snaps = _run(_scene(spec), 120)
    assert abs(snaps[15]["a"][0] + 3.0) < 1e-3  # still waiting at 0.5 s
    speed, yaw_rate = world.velocity("a")
    assert abs(speed - 0.5) < 0.02 and abs(yaw_rate) < 0.02
    assert abs(snaps[-1]["a"][1]) < 0.01 and abs(snaps[-1]["a"][2]) < 0.01  # straight along +x
    # Over the last second it covered 0.5 m.
    assert abs(snaps[-1]["a"][0] - snaps[-31]["a"][0] - 0.5) < 0.02
    world.close()


def test_waypoint_follower_reaches_its_last_point_and_stops():
    points = ((-1.0, 0.0), (1.0, 2.0), (3.0, -2.0))
    spec = _actor("a", (-3.0, 0.0, 0.0), Behavior("waypoints", speed=0.6, points=points))
    world, snaps = _run(_scene(spec), 900)
    assert math.dist(snaps[-1]["a"][:2], points[-1]) < 0.2
    assert math.dist(snaps[-1]["a"][:2], snaps[-31]["a"][:2]) < 1e-3  # standing still
    world.close()


def test_waypoint_follower_loops():
    points = ((-1.0, 0.0), (1.0, 0.0))
    spec = _actor("a", (-2.0, 0.0, 0.0), Behavior("waypoints", speed=0.6, points=points, loop=True))
    world, snaps = _run(_scene(spec), 600)
    xs = [s["a"][0] for s in snaps[150:]]
    assert min(xs) < -0.7 and max(xs) > 0.7  # still travelling between the points
    world.close()


def test_despawn_freezes_the_actor_out_of_reach():
    behavior = Behavior("waypoints", speed=0.6, points=((-1.0, 0.0),), on_finish="despawn")
    world, snaps = _run(_scene(_actor("a", (-3.0, 0.0, 0.0), behavior), ego=(1.0, 0.0, math.pi)), 300)
    assert world.despawned == {"a"}
    x, y, _ = snaps[-1]["a"]
    assert x > 1000.0 and y > 1000.0
    assert snaps[-1]["a"] == snaps[-2]["a"]  # frozen
    # Facing where the actor stood, the ego's LiDAR sees the far wall.
    _, hits = world.raycast(EGO, 1, 6.0, 0.0)
    assert world.body_name(int(hits[0])) == "wall_left"
    assert world.contacts("a") == ((), ())
    world.reset()
    assert world.despawned == set() and world.pose("a").x == pytest.approx(-3.0)
    world.close()


def test_follow_gap_stops_behind_a_stationary_actor_without_contact():
    gap = 0.5
    leader = _actor("lead", (1.0, 0.0, 0.0), Behavior("stationary"))
    follower = _actor(
        "follow", (-3.0, 0.0, 0.0), Behavior("waypoints", speed=0.8, points=((4.0, 0.0),), follow_gap=gap)
    )
    world, snaps = _run(_scene(leader, follower), 300)
    # Back face of the leader minus front face of the follower (both 0.2 m half-length).
    front_gaps = [(s["lead"][0] - 0.2) - (s["follow"][0] + 0.2) for s in snaps]
    assert min(front_gaps) > gap - 0.02
    assert front_gaps[-1] < gap + 0.05  # it closed up rather than stopping early
    assert abs(world.velocity("follow")[0]) < 1e-3
    assert world.contacts("follow") == ((), ())
    world.close()


class _Recorder:
    """A policy that drives straight at full speed and keeps every observation it gets."""

    def __init__(self):
        self.observations = []

    def __call__(self, obs):
        self.observations.append(obs)
        return np.array([1.0, 1.0])


def test_policy_actor_obeys_its_registered_callable():
    policy = _Recorder()
    register_policy("test_straight", policy)
    register_policy("test_spin", lambda obs: np.array([-1.0, 1.0]))
    straight = _actor("s", (-3.0, -2.0, 0.0), Behavior("policy", name="test_straight"))
    spin = _actor("t", (2.0, 2.0, 0.0), Behavior("policy", name="test_spin"))
    world, snaps = _run(_scene(straight, spin), 60)
    assert len(policy.observations) == 60
    obs = policy.observations[-1]
    assert obs.shape == (CONFIG.lidar_beams + 7,) and obs.dtype == np.float32
    assert list(obs[-2:]) == [1.0, 1.0]  # previous action
    speed, _ = world.velocity("s")
    assert abs(speed - CONFIG.max_speed) < 0.05  # wheel radius 0.05 m x 20 rad/s
    assert abs(snaps[-1]["s"][1] + 2.0) < 0.01
    # Spinning on the spot: it stays where it is and turns.
    assert math.dist(snaps[-1]["t"][:2], (2.0, 2.0)) < 0.05
    assert abs(world.velocity("t")[1]) > 1.0
    world.close()


def test_missing_policy_is_a_clear_error():
    spec = _actor("a", (0.0, 0.0, 0.0), Behavior("policy", name="no_such_policy"))
    with pytest.raises(KeyError, match="no policy registered as 'no_such_policy'"):
        make_actor(spec, CONFIG).reset(spec, np.random.default_rng(0))


# ------------------------------------------------------------- in SceneEnv


def _env_run(scene, actions, seed=0):
    """Run SceneEnv on a scene; returns (infos, snapshots, terminated flags)."""
    env = SceneEnv(scene)
    _, info = env.reset(seed=seed)
    infos, snaps, ends = [info], [env.world.snapshot()], []
    for action in actions:
        _, _, terminated, truncated, info = env.step(action)
        infos.append(info)
        snaps.append(env.world.snapshot())
        ends.append(terminated)
        if terminated or truncated:
            break
    env.close()
    return infos, snaps, ends


FORWARD = [np.array([1.0, 1.0], dtype=np.float32)] * 90
STILL = [np.zeros(2, dtype=np.float32)] * 150


def test_ego_touching_an_actor_ends_the_episode_with_its_id():
    scene = _scene(_actor("blocker", (1.0, 0.0, 0.0), Behavior("stationary")), ego=(0.0, 0.0, 0.0))
    infos, _, ends = _env_run(scene, FORWARD)
    assert ends[-1] and infos[-1]["collided"] and infos[-1]["collided_with"] == "blocker"
    assert infos[0]["collided_with"] is None and infos[0]["actor_collisions"] == 0


def test_ego_touching_any_static_body_reports_wall():
    pole = Obstacle(id="pole", shape="cylinder", center=(1.0, 0.0), radius=0.2, tag="pole")
    scene = replace(_scene(ego=(0.0, 0.0, 0.0)), obstacles=(pole,))
    infos, _, ends = _env_run(scene, FORWARD)
    assert ends[-1] and infos[-1]["collided_with"] == "wall"


def test_actor_contacts_are_counted_and_do_not_end_the_episode():
    scene = _scene(
        _actor("c", (3.5, 0.0, 0.0), Behavior("constant_velocity", speed=0.5)),  # into the right wall
        _actor("p", (-2.0, -2.0, 0.0), Behavior("constant_velocity", speed=0.5)),  # p and q head-on
        _actor("q", (0.0, -2.0, math.pi), Behavior("constant_velocity", speed=0.5)),
    )
    infos, _, ends = _env_run(scene, STILL)
    assert len(ends) == len(STILL) and not any(ends)
    assert not any(i["collided"] for i in infos)
    counts = [i["actor_collisions"] for i in infos]
    assert counts[0] == 0 and counts[-1] >= 2
    assert counts == sorted(counts)


def test_lidar_sees_an_actor_ahead_at_the_expected_distance():
    config = EnvConfig()
    n = config.lidar_beams
    beam = n // 2
    angle = -math.pi + beam * 2.0 * math.pi / (n - 1)  # the beam's heading (ego yaw 0)
    d = 2.0
    centre = d + 0.2  # the actor's back face, perpendicular to the beam, is d from the ego centre
    actor = _actor("ahead", (centre * math.cos(angle), centre * math.sin(angle), angle), Behavior("stationary"))
    for scene, expected in ((_scene(actor, ego=(0.0, 0.0, 0.0)), d), (_scene(ego=(0.0, 0.0, 0.0)), None)):
        env = SceneEnv(scene, config)
        obs, _ = env.reset(seed=0)
        seen = float(obs[beam]) * config.lidar_range
        if expected is None:
            assert seen > d + 1.0  # without the actor the beam reaches the wall
        else:
            assert abs(seen - expected) < 0.05
        env.close()


def test_same_seed_gives_identical_ego_and_actor_trajectories():
    scene = _scene(
        _actor("w", (-3.0, 0.0, 0.0), Behavior("waypoints", speed=0.6, points=((0.0, 2.0), (3.0, -1.0)))),
        _actor("c", (2.0, -3.0, 1.0), Behavior("constant_velocity", speed=0.4, start_delay=0.3)),
        ego=(-4.0, -4.0, 0.5),
    )
    actions = list(np.random.default_rng(1).uniform(-1.0, 1.0, (60, 2)).astype(np.float32))
    _, snaps_a, _ = _env_run(scene, actions, seed=5)
    _, snaps_b, _ = _env_run(scene, actions, seed=5)
    assert snaps_a == snaps_b and len(snaps_a) > 30


class _LevelsWithAnActor(LevelSceneSource):
    def scene(self, level_seed):
        scene = super().scene(level_seed)
        gx, gy = scene.ego.goal.position
        return replace(scene, actors=(_actor("bot", (gx, gy, 0.0), Behavior("stationary")),))


def test_actors_do_not_change_the_level_draw_or_the_domain_params():
    config = world_config("R")
    plain, with_actor = SceneEnv(LevelSceneSource(), config), SceneEnv(_LevelsWithAnActor(), config)
    for seed in (0, 1, 2):
        _, info_a = plain.reset(seed=seed)
        _, info_b = with_actor.reset(seed=seed)
        for _ in range(2):  # and the next episodes of the same streams
            assert info_a["level_seed"] == info_b["level_seed"]
            assert info_a["domain_params"] == info_b["domain_params"]
            _, info_a = plain.reset()
            _, info_b = with_actor.reset()
    plain.close()
    with_actor.close()
