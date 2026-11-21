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

`SceneWorld.load(scene, **ego_overrides)` creates bodies in the order `World.load` does: ground,
the four boundary walls (top, bottom, right, left), the scene's obstacles in file order, the ego, then
the actors in file order. Vehicles are addressed by id: `"ego"` and the actors' ids. The world offers
`step`, `actuate(vid, command)`, `push(vid, fx, fy)`, `pose`, `velocity`, `raycast(vid, beams,
range)` (distances and hit body ids; `body_name(body)` maps an id to an obstacle or vehicle id),
`contacts(vid)` (static ids and vehicle ids, separately; the ground is ignored), `reset` and
`snapshot()` (pose of every vehicle by id, for a later viewer).

`SceneEnv(scene_source, config)` takes the existing `EnvConfig`. It uses the time, wheel kinematics,
sensing, reward, randomization and hidden-effect fields, and ignores `arena_size`, `n_obstacles` and
`goal_radius` (the scene provides bounds, obstacles and goal radius). The observation's goal distance
is scaled by the diagonal of the scene's bounds. `scene_source` is one of:

- a `Scene` or a path to a scene file (`FixedSceneSource`: the same scene for every level seed);
- `LevelSceneSource(arena_size, n_obstacles)`: `generate_level(level_seed, ...)` through `level_to_scene`;
- any picklable object with a `scene(level_seed) -> Scene` method.

The first scene (level seed 0) fixes the ego vehicle type and so the action and observation spaces; a
later scene with another ego type is an error. The domain parameters `mass` and `lateral_friction`
replace the ego vehicle's own parameters every episode, as in `SynthaxEnv`. In Stage 6B the ego
touching an actor also ends the episode as a collision; Stage 6C refines this (`collided_with`).

**Random streams**: as `SynthaxEnv` (`docs/seeds.md`), except that the environment seed is split
with `SeedSequence(seed).spawn(3)`. Children 0 and 1 (parameters, hidden effects) equal the children
of `SynthaxEnv`'s `spawn(2)`; child 2 is the actor stream (unused until Stage 6C).

**Extension points** for a subclass (Phase 7 car): `_observation_space`, `_ego_overrides`,
`_physical_command`, `_collided`, `_reward`, `_episode_end`, `_goal_distance`, `_observation`,
`_info`. The action space has the ego vehicle's `action_dim`.

## Run a scene

```python
import synthax.sim  # registers Synthax-Scene-v0
import gymnasium as gym
from synthax.eval import world_config

env = gym.make("Synthax-Scene-v0", scene_source="scenes/two_rooms.json", config=world_config("R"))
obs, info = env.reset(seed=0)
obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
```

`import synthax.sim` is needed until the Stage 6C consolidation registers the id in `synthax`.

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

The parity tests are what keeps the copies honest: any drift shows up as an inequality.
