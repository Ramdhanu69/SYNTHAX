# The junction scenario

An ego car approaches a four-way road junction and must cross or turn through it without
touching anything, among traffic bots. Every episode is a seeded, live simulation: the level seed
fixes the junction, the ego's intent and the traffic, and a different seed gives a different
scenario. Stage 7A built the car, the junction, the traffic and a scripted driver. Stage 7B built
the environment `Synthax-Junction-v0` and the training and evaluation scripts. Training results
come in Stage 7C.

## Scale

Model scale. The physics keeps the engine's constants (240 Hz physics, 30 Hz control, 6 m LiDAR,
10 m arena), so the car is toy-sized (0.5 m long) and the road is a model road (0.55 m lanes).
Speeds, distances and times below are at this scale. They are not real-road values.

## Layout

`synthax.scene.scenarios.generate_junction(seed, traffic_level, config)` returns a `Scene` (pure
data, no PyBullet):

- A 10 x 10 m arena (bounds ±5 m, boundary walls). The junction centre is the origin; the four
  arms run along the axes.
- One lane per direction, `lane_width` 0.55 m, and a 0.25 m sidewalk strip between each road edge
  and a building. The four corner blocks (tag `building`) are squares from ±0.8 m out to the
  bounds, so the roads form a plus shape and each arm is 4.2 m long. The sidewalk was not in the
  original plan; it was added in 7A, and the owner approved keeping it. Without it, the kerbs
  would sit at the road edge, and a car whose smallest turning radius is 0.52 m could not make
  the short turn inside its lane (lane centre radius 0.275 m). The sidewalk is flat open space,
  not a separate body. A car may cross it without a collision, and only the buildings and the
  boundary walls end an episode. `JunctionConfig(sidewalk=...)` sets its width (0.25 m by default).
- Lane centre lines are paths of kind `lane` (`lane_<arm>_in`, `lane_<arm>_out`).
- The conflict zone is the square |x|, |y| <= 0.8 m (`metadata.zone`). The stop line
  (`metadata.stop_line`) crosses the ego's lane at y = -0.8 m.
- Traffic keeps to the left (India) by default. `JunctionConfig(drive_side="right")` builds the
  left-hand layout and mirrors it in x: east and west swap, and so do left and right turns. The
  same seed is the mirror image of the same scenario.
- Turns are 90 degree arcs of radius 0.7 m tangent to both lane centre lines.

## Ego

The ego is a `car` on the south arm, 4.0 m from the centre, heading north. Its intent is drawn
from the seed only (straight, left or right, uniformly), so every traffic level of a seed has the
same intent. Its route is the path `ego_route` (kind `route`), and its goal (radius 0.4 m) is the
route's end, 4.0 m out on the exit arm's outgoing lane. Rules: unprotected junction, no signals;
the ego must stop at the stop line and give way to cross traffic. Success means reaching the goal
without touching anything. Touching a wall, a building or a bot ends the episode. The timeout is
40 s (`junction_config()`).

## Car model

`CarVehicle` (vehicle type `car`, `src/synthax/sim/vehicles/car.py`):

| Item | Value |
| --- | --- |
| Body half-extents | 0.25 x 0.12 x 0.05 m |
| Mass, lateral friction | 1.2 kg, 0.8 |
| Wheelbase | 0.30 m |
| Steering | at most 30 degrees, changes at 3 rad/s |
| Speed | 0 to 1.5 m/s (no reverse), target rises at 2 m/s^2, falls at 4 m/s^2 |

The command is `(steer, throttle)` in [-1, 1]. `steer` sets the target steering angle. A positive
`throttle` raises a target speed at `throttle` x 2 m/s^2, and a negative one lowers it at
`|throttle|` x 4 m/s^2. Every physics step, the same `tyre_force_step` as the robot tracks the speed
`speed_scale` x target and the yaw rate measured forward speed x tan(steering) / wheelbase. So mass
and grip still matter: low grip means understeer and slides. Car parameters are `mass`,
`lateral_friction` and `speed_scale`. The environment sets `speed_scale = wheel_radius / nominal`,
so the registry's wheel-radius error becomes a speedometer calibration error.

Measured: 90% of top speed after 0.81 s; a turning radius of 0.53 m at full steer (kinematic 0.52 m);
from 1.47 m/s at full steer, a radius of 0.53, 0.53 and 0.69 m at friction 0.8, 0.4 and 0.1. A
5 kg car reaches 0.37 m/s after 0.5 s of full throttle, against 0.78 m/s for the 1.2 kg car. Tilt
stays below 1 degree at every corner of the mass, friction and wheel-radius ranges (training range
and hard limits), as `tests/test_sim_car.py` checks.

## Traffic

| Level | Bots | Speed (m/s) | Follow gap | Start delays |
| --- | --- | --- | --- | --- |
| 0 none | 0 | - | - | - |
| 1 light | 1 to 2 | 0.5 to 0.9 | 0.5 m | 0 to 15 s |
| 2 normal | 3 to 4 | 0.5 to 0.9 | 0.5 m | 0 to 15 s |
| 3 dense and fast (held-out only) | 5 to 6 | 0.65 to 1.17 | 0.35 m | 0 to 10 s |

Bots enter from the east, north and west arms; the ego's inbound lane is never used by bots. Each
bot gets an exit arm (straight, left or right, uniformly), a spawn slot 2.6, 3.5 or 4.4 m out on its
inbound lane (front first, ±0.1 m), a speed and a start delay, all drawn from
`default_rng([seed, traffic_level])`. On each arm the front bot starts first. A bot's route ends
4.7 m out on its exit arm, where it despawns (`on_finish: despawn`), so exits never jam.

Bots are `TrafficCar` actors (`src/synthax/sim/actors/traffic.py`). `CarSceneEnv` uses them for car
actors with a `waypoints` behaviour. They do this:

- Keep their lane by pure pursuit (lookahead 0.5 m) at their route speed, slowing for curvature
  (lateral acceleration at most 1.5 m/s^2).
- Follow the car ahead: any vehicle within 0.35 m of the route ahead and heading within 75 degrees
  of it, with speed limited to 1/s x (gap - follow gap).
- Keep the junction rule among themselves. A bot about to enter the conflict zone waits while a bot
  from another arm is in it or committed to it, or while a bot from another arm with a lower index
  is also about to enter.
- Otherwise ignore the ego: they never give way to it.

Following counts only vehicles, not walls. The Phase 6 `WaypointFollower` gap rays see walls, so
they would stop a bot short of its despawn point near the boundary wall.

## The oracle

`JunctionOracle` (`src/synthax/sim/junction_oracle.py`) is a scripted driver with privileged state.
It does this:

1. It follows `ego_route` by pure pursuit at up to 1.0 m/s and brakes gently, so its front bumper
   stops 0.05 m before the stop line.
2. At the line it waits until a gap check passes. The ego is swept along its route from rest (0.2 s
   reaction, then 1.0 m/s^2) until its rear is past the conflict zone. Each bot may be anywhere
   between its current route position (it may stop) and the farthest it could reach (start delay,
   current speed rising at 2 m/s^2 to its route speed), assumed 0.5 s early. The check fails if any
   such position comes within 0.85 m along or 0.45 m across the ego's predicted pose.
3. Once going, it keeps to the route, follows cars heading its way (gap 0.3 m) and brakes for
   anything else on its route (gap 0.1 m).

Results (world D, level seeds 40000 to 40099 at levels 0, 1 and 2, the first version with no
tuning; full tables in `docs/junction_oracle.md`):

| Level | Success | Collision | Timeout | Median time to goal |
| --- | --- | --- | --- | --- |
| 0 | 100 / 100 | 0 | 0 | 8.7 s |
| 1 | 100 / 100 | 0 | 0 | 8.7 s |
| 2 | 100 / 100 | 0 | 0 | 8.9 s |

All 300 episodes succeeded (Wilson 95% interval 0.99 to 1.00), so there are no failures to explain.
The smallest clearance to a bot was 0.243 m. Bots had no collision with each other or with a wall in
the 200 episodes at levels 1 and 2. The oracle waited at the line for more than 0.1 s in 21 of the
100 episodes at level 1 and 45 of the 100 at level 2, for up to 15.6 s. In the other episodes the
junction was clear when it arrived.

Traffic level 3 (dense and fast, a held-out world; the oracle was not tuned for it), the same
level seeds: 100 of 100 successes (Wilson 0.96 to 1.00), no collision, no timeout, median time to
goal 18.3 s, median wait at the line 10.2 s, smallest clearance 0.241 m, no bot collisions. Dense
traffic about doubles the time to goal, mostly by waiting at the line; the smallest clearance is about
the same as at levels 0 to 2.

## The environment: `Synthax-Junction-v0`

`JunctionEnv` (`src/synthax/sim/junction_env.py`) subclasses `CarSceneEnv`, which subclasses
`SceneEnv`. Importing `synthax.sim` registers it:

```python
import gymnasium as gym
import synthax.sim  # registers Synthax-Junction-v0

env = gym.make("Synthax-Junction-v0", traffic_level=(0, 1, 2), drive_side="left", perception="lidar+tracks")
obs, info = env.reset(seed=0, options={"level_seed": 40007})
```

| Option | Values | Default |
| --- | --- | --- |
| `traffic_level` | 0 to 3, or a tuple of levels; level `levels[level_seed % len(levels)]` is used for each episode | `(0, 1, 2)` |
| `drive_side` | `"left"` (India) or `"right"` (the mirror image of the same seed) | `"left"` |
| `perception` | `"lidar"`, `"tracks"` or `"lidar+tracks"` | `"lidar+tracks"` |
| `config` | an `EnvConfig`; `randomization` and `hidden_effects` work as in Phase 5 | `junction_config()` (40 s) |

**Action**: `Box(-1, 1, (2,))`, the car's `(steer, throttle)`. Command delay, backlash and the
hidden effects' vibration act on it as in `SceneEnv`.

**Observation**: flat float32, and every value is in [-1, 1]. The blocks come in this order. The
LiDAR block is present only when `perception` includes `lidar`, and the track block only when it
includes `tracks`, so the size is 39 (`lidar+tracks`), 27 (`lidar`) or 23 (`tracks`).

| Block | Size | Value |
| --- | --- | --- |
| LiDAR | 16 | range / 6 m, with the episode's LiDAR noise and dropout; it sees bots |
| Cross-track error | 1 | signed distance of the ego centre left of the route / 1 m, clipped |
| Heading error | 1 | (route heading - ego yaw) / pi, wrapped |
| Route left | 1 | fraction of the route length still ahead |
| Intent | 3 | one-hot: straight, left, right |
| Speed | 1 | forward speed / 1.5 m/s |
| Yaw rate | 1 | yaw rate / 2.89 rad/s (top speed at full steer) |
| Steering | 1 | current steering angle / 30 degrees |
| Previous action | 2 | steer, throttle |
| Tracks | 3 x 4 | the 3 nearest active bots within 6 m (centre distance), nearest first: relative x, y / 6 m and relative vx, vy / 3 m/s, all in the ego frame; zeros where there are fewer |

The route position comes from projecting the ego onto `ego_route`, searching only the next 1 m of
route, so the position never goes backwards. Tracks are privileged "detected objects": the true
poses and velocities of the bots, where each track is missed with the LiDAR dropout probability,
and its position gets Gaussian noise with the LiDAR noise standard deviation (velocities are not
noised). Bots that have not started yet are stationary tracks. Despawned bots are not tracked.

**Reward** per step: route progress in metres (the change of the route position, not of the
straight-line goal distance) - 0.01, -10 on a collision, +10 on success. The weights are
`EnvConfig`'s `progress_weight`, `time_penalty`, `collision_penalty` and `goal_bonus`. An oracle
episode returns about the route length - 0.4 m - 0.01 x steps + 10.

**Episode end**: success when the ego is within 0.4 m of the goal without contact (terminated);
contact with a wall, a building or a bot (terminated, `collided_with` is `"wall"` or the bot id);
40 s (truncated).

**info**: `SceneEnv`'s keys (`level_seed`, `success`, `collided`, `collided_with`,
`actor_collisions`, `distance_to_goal`, `episode_steps`, `domain_params`, `param_rejections`)
plus `traffic_level`, `intent` and `min_clearance` (the smallest closest-points distance from
the ego to any bot so far, read once per control step, 6 m when no bot was nearer).

**Random streams.** The level seed fixes the scenario: the junction, the intent (from
`default_rng(level_seed)`) and the traffic (from `default_rng([level_seed, traffic_level])`).
The environment seed fixes everything physical through `SceneEnv`'s streams: domain parameters,
the sensor noise generator (LiDAR and tracks), the hidden effects, and an actor stream that the
car bots do not use. So adding bots or changing the traffic level does not change the
`domain_params` drawn for the same environment seed (`tests/test_junction_env.py` checks this).
`reset(options={"params": {...}})` forces parameters as in `SceneEnv`. Without a `level_seed`
option the level seed is drawn from the environment's own generator (0 to 2^31 - 2, as in
Phase 5). Pass it explicitly when the seed ranges matter.

Speed, one process with the oracle driving (`scripts/junction_fingerprint.py`: level seeds 40000
to 40009, median of three runs; Ryzen 5 5600H, no training job running, desktop in use, so single
runs vary by up to about 18%): about 1,640 control steps/s at level 0, 1,020 at level 1, 760 at
level 2, 590 at level 3, and 750 at level 2 with randomization (k = 1). Before the performance pass
(measured in Phase 7, see git history), the same runs gave 1,490, 890, 610, 440 and 590. The pass did not change
behaviour: `scripts/junction_fingerprint.py` prints a SHA-256 over every observation, reward and
info of these episodes, and the digest stayed the same. Run it before and after any change that
should not change behaviour.

## Training and evaluation

`scripts/train_junction.py` trains PPO (`MlpPolicy` [64, 64], 8 environments, `n_steps` 512,
batch 256, 10 epochs, learning rate 3e-4 decaying linearly to 0, entropy 0, reward-only
`VecNormalize`). It saves checkpoints every 250,000 steps. Every 250,000 steps it also evaluates
on validation levels 50000 to 50099 (traffic levels cycled, in the run's own world, environment
seed = level seed) and keeps the best result as `best_model.zip` and `best_vecnormalize.pkl`.
`config.json` records every seed, the versions and the commit.

```
python scripts/train_junction.py --run-name car_a_v1 --total-timesteps 2000000 --seed 0 --randomization off --traffic-levels 0,1,2
python scripts/evaluate_junction.py --model runs/car_a_v1/best_model.zip --vecnormalize runs/car_a_v1/best_vecnormalize.pkl --workers 2
python scripts/evaluate_junction.py --model oracle --workers 2
```

`scripts/evaluate_junction.py` runs one deterministic episode per held-out level seed (60000 to
60299 by default, environment seed = level seed) in four worlds:

| World | Parameters | Traffic levels |
| --- | --- | --- |
| D | nominal | 0, 1, 2 (cycled) |
| R | registry at k = 1 | 0, 1, 2 |
| E | registry at k = 3 | 0, 1, 2 |
| T+ | nominal | 3 |

It writes `runs/<name>/junction_eval.json` (one record per episode) and a Markdown table with
Wilson intervals by world, intent and traffic level. `--model oracle` gives the oracle reference.

## Running the oracle

```python
from synthax.sim.junction_env import JunctionEnv
from synthax.sim.junction_oracle import JunctionOracle

env = JunctionEnv(traffic_level=2)
oracle = JunctionOracle(env)
obs, info = env.reset(seed=0, options={"level_seed": 40007})
done = False
while not done:
    obs, reward, terminated, truncated, info = env.step(oracle(obs))
    done = terminated or truncated
```

`python scripts/run_junction_oracle.py --first 40000 --count 100 --levels 0,1,2 --workers 2`
regenerates the level 0 to 2 tables in `docs/junction_oracle.md`. The level 3 section was made
with `--levels 3` and appended by hand.

## Not done yet

- Training and the held-out evaluation (Stage 7C).
- Pedestrians: skipped in Phase 7 (owner decision, 2026-11-22).
