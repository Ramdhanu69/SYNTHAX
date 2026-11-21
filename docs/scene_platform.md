# Scene platform

The scene platform runs any `Scene` (see `docs/scene_format.md`) as a physics simulation and a
Gymnasium environment. It is built beside the frozen `Synthax-v0` code, which it imports but never
changes, so the Phase 5 results stay reproducible.

## Architecture

| Module | Role |
| --- | --- |
| `synthax.scene` | Pure data: the scene format, validator, converter to and from levels, occupancy grid. No physics. |
| `synthax.sim.vehicles.tyre` | `tyre_force_step`: the force controller of `World.drive_force`, copied verbatim as a function of a body. |
| `synthax.sim.vehicles.base` | The `Vehicle` interface and the registry (`register_vehicle`, `make_vehicle`). |
| `synthax.sim.vehicles.diffdrive` | `DiffDriveVehicle`: the existing robot (same box, mass, friction, controller). |
| `synthax.sim.scene_world` | `SceneWorld`: one PyBullet DIRECT client with ground, static obstacles, the ego and the actors. |
| `synthax.sim.scene_env` | `SceneEnv` (registered as `Synthax-Scene-v0`) and the scene sources. |
| `synthax.sim.actors` | The `Actor` interface, `WorldView`, scripted actors (`scripted.py`) and policy actors (`policy.py`). |
| `synthax.sim.oracle` | `SceneOracle`: the scripted route-following driver for scenes. |
| `synthax.sim.trace` | `TraceRecorder` and `load_trace`: the JSON replay format. |

`SceneWorld.load(scene, **ego_overrides)` creates bodies in the order `World.load` does: ground,
the four boundary walls (top, bottom, right, left), the scene's obstacles in file order, the ego, then
the actors in file order. Vehicles are addressed by id: `"ego"` and the actors' ids. The world offers
`step`, `actuate(vid, command)`, `push(vid, fx, fy)`, `pose`, `velocity`, `raycast(vid, beams,
range)` (distances and hit body ids; `body_name(body)` maps an id to an obstacle or vehicle id),
`contacts(vid)` (static ids and vehicle ids, separately; the ground is ignored), `despawn(vid)`,
`reset` and `snapshot()` (pose of every vehicle by id, for a later viewer).

`SceneEnv(scene_source, config)` takes the existing `EnvConfig`. It uses the time, wheel kinematics,
sensing, reward, randomization and hidden-effect fields, and ignores `arena_size`, `n_obstacles` and
`goal_radius` (the scene provides bounds, obstacles and goal radius). The observation's goal distance
is scaled by the diagonal of the scene's bounds. `scene_source` is one of:

- a `Scene` or a path to a scene file (`FixedSceneSource`: the same scene for every level seed);
- `LevelSceneSource(arena_size, n_obstacles)`: `generate_level(level_seed, ...)` through `level_to_scene`;
- any picklable object with a `scene(level_seed) -> Scene` method.

The first scene (level seed 0) fixes the ego vehicle type and so the action and observation spaces; a
later scene with another ego type is an error. The domain parameters `mass` and `lateral_friction`
replace the ego vehicle's own parameters every episode, as in `SynthaxEnv`.

**Random streams**: as `SynthaxEnv` (`docs/seeds.md`), except that the environment seed is split
with `SeedSequence(seed).spawn(3)`. Children 0 and 1 (parameters, hidden effects) equal the children
of `SynthaxEnv`'s `spawn(2)`; child 2 is the actor stream, passed to every actor's `reset`. Scene
format version 1 has no jitter field, so no built-in actor draws from it yet; actors therefore never
change the level draw or the domain parameters (tested).

**Extension points** for a subclass (Phase 7 car): `_observation_space`, `_ego_overrides`,
`_physical_command`, `_collided`, `_reward`, `_episode_end`, `_goal_distance`, `_observation`,
`_info`. The action space has the ego vehicle's `action_dim`. `_collided` returns `"wall"`, an actor
id or None; `_actor_commands` and `_count_actor_collisions` run the actors.

## Run a scene

```python
import synthax.sim  # registers Synthax-Scene-v0
import gymnasium as gym
from synthax.eval import world_config

env = gym.make("Synthax-Scene-v0", scene_source="scenes/two_rooms.json", config=world_config("R"))
obs, info = env.reset(seed=0)
obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
```

`import synthax.sim` is needed until the consolidation registers the id in `synthax` (pending:
it waits for Phase 5 Stage E).

`python scripts/scene_demo.py` runs `two_rooms` with two crossing actors, drives the ego with
`SceneOracle`, prints a text trace and writes `runs/scene_demo_trace.json` (`--out` to change it). With
seed 0 the left crosser passes behind the ego and the right one hits it: the episode ends after 218
steps with `collided_with == "crosser_right"`.

## Actors

`SceneEnv.reset` builds one actor per `scene.actors` entry (`make_actor`, by behaviour type) and
calls `actor.reset(spec, actor_rng)`. In every `step` each active actor gets a `WorldView` (time since
the episode start, the scene, poses, velocities, half-extents, raycasts; nothing that changes the
world) and returns one physical command for its vehicle (diffdrive: forward speed in m/s, yaw rate
in rad/s), applied on every physics step of that control step. The ego's LiDAR sees actors like any
other body.

| Behaviour | What it does |
| --- | --- |
| `stationary` | Commands zero speed; the tyre controller holds it in place. |
| `constant_velocity` | Zero until `start_delay` seconds, then `speed` straight ahead (yaw rate 0). |
| `waypoints` | Pure pursuit on the points in order at `speed` after `start_delay`: speed divided by `1 + 0.5·|curvature|`, turn on the spot when the point is behind, a point counts as reached within 0.15 m. After the last point: start over (`loop`), stop there (`on_finish: stop`, slowing to 1/s × distance on the way in) or despawn (`on_finish: despawn`). `follow_gap` > 0: five rays over ±0.3 rad ahead measure the gap from the actor's front to any body; speed is limited to 1/s × (gap − `follow_gap`), so it stops with the gap kept. |
| `policy` | `register_policy(name, fn)`: `fn(observation)` returns a normalized `(left, right)` wheel command. The observation has the ego's layout without sensor noise, aimed at the scene's ego goal (version 1 gives actors no goal); commands use the config's nominal wheel radius. An unregistered name raises `KeyError` at reset. |

**Despawn** (`SceneWorld.despawn`): the body is moved 1000 m beyond the bounds' upper corner (10 m
apart per vehicle), its velocity is zeroed, its mass set to 0 (static) and its collision mask to 0.
It stays in `snapshot()` at that pose; `reset` brings it back.

**Collision semantics** (`info` keys added to the shared ones):

- The ego touching any static body (a boundary wall or any obstacle) ends the episode with
  `info["collided_with"] == "wall"`; touching an actor ends it with that actor's id. If both happen
  in the same physics step, `"wall"` wins. `collided`, the penalty and termination are as before.
- `info["actor_collisions"]`: the number of new contacts in this episode between an actor and a
  static body or another actor. Contacts are read once per control step after the physics steps; a
  pair that stays in contact counts once, and again only after separating. They never end the episode.
- `collided_with` is None and `actor_collisions` 0 after `reset`.

## Scene oracle

`SceneOracle(env)` is `OraclePolicy` for scenes: `plan_scene_path(scene)` runs A* on
`scene.raster.occupancy_grid` with the oracle's three inflations, then the same line-of-sight
smoothing and densifying; `__call__` is the oracle's pure pursuit on the ego's true pose. It replans
when the environment loads a new scene object and restarts the route at every episode start (so a
fixed scene works across episodes). It ignores actors. On level scenes it matches `OraclePolicy`:
same success, collision and step count for level seeds 0 to 29 (world D), and equal planned paths
(`tests/test_sim_oracle.py`).

## Trace format

`TraceRecorder(scene_name, dt)`; call `record(env.world.snapshot(), info)` after `reset` and after
every `step`, then `save(path)`. `load_trace(path)` reads it back (a file without exactly the keys
`scene`, `dt`, `frames` raises `ValueError`). The JSON is compact:

```json
{"scene": "two_rooms", "dt": 0.0333,
 "frames": [{"step": 0, "poses": {"ego": [x, y, yaw], "a1": [x, y, yaw]}, "events": []},
            {"step": 1, "poses": {...}, "events": [{"type": "collision", "with": "a1"}]}]}
```

`dt` is the time between frames (one control step). Events: `{"type": "collision", "with": "wall"
or an actor id}` (the ego's), `{"type": "goal"}`, `{"type": "actor_collision", "count": n}` (n new
actor contacts in that step). A despawned actor keeps appearing at its far pose.

## Add a vehicle type

1. Subclass `Vehicle` in `synthax/sim/vehicles/<name>.py`: set `type_name` (one of the names in
   `scene.schema.VEHICLE_TYPES`, or add the name there in a new format version), `action_dim` and
   `half_extents`; take a parameter dict in `__init__` and reject unknown keys; implement `params`,
   `spawn(cid, pose)` (create the body, set `self.cid` and `self.body`) and
   `actuate(command, timestep, gravity)` (once per physics step).
2. Decorate the class with `@register_vehicle` and import the module in `synthax/sim/vehicles/__init__.py`.
3. Subclass `SceneEnv` and override the extension points that differ (at least
   `_physical_command`, usually `_observation_space` and `_observation`).

Until then, `car`, `pedestrian` and `drone` raise `NotImplementedError("vehicle type ... is not
implemented yet")`; an unknown name raises `ValueError`.

## Parity results

`tests/test_sim_parity.py`, measured 2026-11-21: **exactly equal, no tolerance needed.** For level
seeds 0, 1, 2, 3, 5, 17, 99 and the worlds D, R (k = 1), HRP and R with the HRP hidden effects,
`SceneEnv(LevelSceneSource())` and `SynthaxEnv` were run for 120 control steps with the same
forward-biased pseudo-random actions (8 of the 28 runs end in a collision and continue after a
reset). Observation, reward, terminated, truncated and the seven shared `info` keys (`level_seed`,
`success`, `collided`, `distance_to_goal`, `episode_steps`, `domain_params`, `param_rejections`) are
equal at every step. Oracle actions recorded on `SynthaxEnv` and replayed on `SceneEnv` (worlds D
and R with hidden effects, levels 0 to 2) give equal episodes through to the goal, and
`scenes/level_seed_7.json` matches level 7. Also equal: raycasts, poses, velocities and wall contacts
of `SceneWorld` and `World` on the same level, before and after 30 driven steps
(`tests/test_sim_world.py`), and `tyre_force_step` against `World.drive_force` for mass 0.2 and 5 kg
and friction 0.05 and 1.5 (`tests/test_sim_tyre.py`).

## Throughput

Measured while a training job was running (other Python processes active), so the absolute numbers
are low and noisy; no gate. Same machine and software as in `docs/PHASE6_STATUS.md` (Ryzen 5 5600H,
Windows 11, Python 3.11.18, numpy 2.4.6, gymnasium 1.3.0, pybullet 3.2.5). World D, random actions,
4 s per environment, reset on episode end:

| Environment | Control steps per second |
| --- | --- |
| `SynthaxEnv` | 1540 |
| `SceneEnv` (`LevelSceneSource`) | 1594 |
| Ratio SceneEnv / SynthaxEnv | 1.035 |

One run of each; a difference this small is within run-to-run noise.

## Known duplication

On purpose, the new code copies code from the frozen engine instead of sharing it, because the
frozen files may not change:

- `tyre_force_step` is `World.drive_force` (and `_clip`) verbatim.
- `DiffDriveVehicle.spawn` is `World._spawn_robot`; `Vehicle.pose` and `Vehicle.velocity` are
  `World.robot_pose` and `World.robot_velocity`.
- `SceneWorld._reset_scene`, `push`, `step` and `raycast` repeat `World`'s; `_add_static` extends
  `World._add_static_box` with obstacle height, yaw and cylinders.
- `SceneEnv.reset`, `step` and the observation, reward and termination methods repeat
  `SynthaxEnv`'s.
- `synthax.sim.oracle`: `_shortcut`, `_visible` and the pursuit law in `SceneOracle.__call__` repeat
  `synthax.oracle.policy` with the scene's bounds in place of the arena size (`_densify`, `_wrap`,
  `INFLATIONS` and `WAYPOINT_SPACING` are imported).
- `PolicyActor.observation` repeats `SceneEnv._observation` without the sensor corruption.

The parity tests are what keeps the copies honest: any drift shows up as an inequality.
