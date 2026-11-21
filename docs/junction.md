# The junction scenario

An ego car approaches a four-way road junction and must cross or turn through it without
touching anything, among traffic bots. Every episode is a seeded, live simulation: the level seed
fixes the junction, the ego's intent and the traffic, and a different seed gives a different
scenario. This is the first version (Stage 7A: car, junction, traffic, scripted driver). The
environment contract and training results come in Stages 7B and 7C.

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
  bounds, so the roads form a plus shape and each arm is 4.2 m long. The sidewalk is a design
  choice: with kerbs at the road edge, a car whose smallest turning radius is 0.52 m could not
  make the short turn inside its lane (lane centre radius 0.275 m).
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

## Running it

```python
from synthax.sim.car_env import CarSceneEnv, JunctionSource, junction_config
from synthax.sim.junction_oracle import JunctionOracle

env = CarSceneEnv(JunctionSource(traffic_level=2), junction_config())
oracle = JunctionOracle(env)
obs, info = env.reset(seed=0, options={"level_seed": 40007})
done = False
while not done:
    obs, reward, terminated, truncated, info = env.step(oracle(obs))
    done = terminated or truncated
```

`python scripts/run_junction_oracle.py --first 40000 --count 100 --levels 0,1,2 --workers 2`
regenerates `docs/junction_oracle.md`.

## Not done in 7A

- `CarSceneEnv` still uses `SceneEnv`'s diffdrive-style observation and reward. `JunctionEnv`
  (Stage 7B) defines the junction observation, the route-progress reward and the `info` keys.
- Pedestrians (the stretch item) are not built. Registering a `pedestrian` vehicle would also need
  another change to the Phase 6 "unimplemented vehicle type" tests.
