# SYNTHAX project context

One document to read before changing the code. Paths are relative to the repository root.

## What SYNTHAX is
A headless PyBullet + Gymnasium engine, as a Python library, that runs on a laptop CPU. It measures how robust
Reinforcement Learning agents are when the world changes (domain shift). The central experiment: Model A (PPO, fixed
parameters) against Model B (same, domain randomization). On top: a data-only scene format, a car junction environment
and a live local dashboard in the browser. The engine is the product; the dashboard is an optional layer. See
`SYNOPSIS.md`.

## Status (2026-12-16): submission-ready, tag `v1.0.5-submission` (earlier tags `v1.0-submission` to `v1.0.4-submission`)
**Done**
- Phases 1 to 4: engine, `SynthaxEnv` and oracle, domain randomization, Model A. Held-out success 808/1000 = 80.8%
  (target 90% not met; accepted by the owner). `docs/model_a.md`.
- Phase 5 (tag `phase5-results`): pipeline, nine trainings, evaluation of all 10 models, `docs/report.md`. Success in
  HRP: Model B 67.9% against Model A 77.0% (p = 0.9524, Cliff's delta -0.60). **Criterion 3 not met.**
  B is flatter over k (69.0% to 67.2% against 78.4% to 67.2%), but it is never above A.
- Phase 6: scene platform (consolidation still pending, see below).
- Phase 7 Stages 7A and 7B: car, junction, traffic, junction oracle, `JunctionEnv`, junction scripts.
- Image importer, live server and 2D client, demo view, replay and HTML export, model loading (`.npz`, built-ins, policy
  file), batch evaluation jobs, A/B compare, opt-in training launcher.
- Scene utilities: stats, diff, ASCII preview, SVG export, validation script, parking lot and lane change generators,
  trace summary and CSV.
- 01 app shell: `python -m synthax.app` (native window), home screen with Car bot / Drone bot / Custom tiles and hash
  routes, simple Car console (the old panels under Advanced), chase / cockpit / bird's-eye / free cameras, fixed 1080p
  backing store with quality tiers, the new look (sky glow, fog, lighting, kerbs, buildings, car models). `docs/app.md`.
- 02 custom maps and bots: parked and slow cars of the parking lot and lane change scenes now run; `PathFollower`;
  custom map documents (`scene/custom.py`) and `/api/custom/*`; the map editor on `#/custom` (tools, undo, snapping,
  three examples, Save / Open, Test it with the path follower, a model or random); extra junction bots (up to 4, drivers
  oracle, path, blank or a model) from the Bots panel under Advanced, with their own colours in the view, brackets and
  HUD; `scripts/custom_check.py`.
- 03a goal-only learner: `GoalEnv` (`Synthax-Goal-v0`; no route, steer and throttle only), `CustomSource` (seeded
  jitter) and `JunctionGoalSource`, the staged `Curriculum`, `scripts/train_goal.py` and `scripts/evaluate_goal.py`.
  Only 100,000-step smoke runs so far (results under "How to run"); no full training.
- 03b training view: `train_goal.py` writes `latest.npz` at checkpoints and milestone models (`milestones/NN_label.npz`:
  untrained, `stage_<x>` on each promotion, final) with `milestones.json`; `train/progress.py` summarizes a run;
  `/api/train/start|status|progress|stop|milestones` (on in the app unless `--no-train`); goal models drive the ego and
  junction bots (`sim/goal_seat.py`) and run in eval jobs on saved maps (`map`) with the `path` expert. In the app:
  Train a bot (map editor and Car console) with Quick try / Proper / Long, the `#/train` panel (learning curve, stage
  in plain words, speed, time left, Stop, Watch it now), the `#/journey` screen (milestones side by side in the compare
  view, 50-try report card) and blank junction bots given a trained bot. `scripts/train_check.py`. Only fake runs in
  tests at that stage (real Quick tries were run from the app later, see 07 and 08).
- 04 minimal drone (`src/synthax/drone`): a quadrotor in PyBullet (thrust and body rates, inner rate loop), seeded
  scenes (`field_easy`, `field_dense`, `tunnel`), a scripted autopilot (A* on a 0.25 m 3D grid, smoothing, speed
  profile, cascaded control; no learning), `DroneEnv` (`Synthax-Drone-v0`, goal-only), drone sessions on the server
  (autopilot, random, `model:<id>`), the `#/drone` screen in pseudo-3D (scene cards, Who flies?, Play / Pause /
  Restart, speed, status line, altitude and speed readout, four cameras, seed under Advanced), drone eval jobs
  (`drone:<scene>`, model `autopilot`), `scripts/evaluate_drone.py` and `scripts/drone_check.py`. Autopilot results
  under "How to run". (The drone learner came later, in 12.)
- 07 QA fixes (2026-12-09): `docs/DEMO.md` dry run with corrected seeds and steps (drone demo seed 60019: body
  clearance of at least 0.2 m in all three scenes; seeds 60000 to 60099 measured); the header says "Connection lost,
  trying again" only after 4 s of a failing stream and the page reloads its session when the stream is gone for good;
  the map editor hides the route unless the Route tool is in use and says the bot is not told the route; Train a bot
  is the editor's primary button; smaller layout and wording fixes. A Quick try training was run from the app once.
- 08 polish and hardening (2026-12-10 to 12-11): 11 open problems from the QA report fixed (layout, wording, camera and
  hover details). Five server bugs found by new tests and fixed: oversized error strings, unknown model and run ids
  answered 400 instead of 404, simultaneous creates passing the session cap, an eval job left running on shutdown, a
  damaged map file breaking the saved-maps list. Accessibility: focus rings, named controls, keyboard use of tiles
  and buttons, Escape and focus return in dialogs, 4.5:1 contrast on blue buttons, reduced motion. Six screenshots in
  `docs/img/` and the README; demo script corrected on the final app. Final check (`scripts/final_check.py`,
  2026-12-11, on commit 15372d8): app, demo, custom, model, train and drone checks and `pytest -q` all PASS.
- 11 keep trying (2026-12-15): the Car console has a Keep trying switch (Custom's Test it opens the Car screen, so it
  serves both): on by default for a trained model or a blank bot, off for the expert. When an attempt ends the banner
  stays 1.5 s, then the next attempt starts on the next seed (`seed`, then `play`, in the same session); the HUD shows
  "Attempt N" and a tally of arrived, crashed and timed out; Pause or Space stops the loop, Restart starts it over
  (`keeptrying.js`, `tryingview.js`). Watch it now on a run that is still training follows it: driver
  `model:run:<run>` loads the run's newest `latest.npz` at every reset and the HUD says "model after N steps" (the
  newest checkpoint file). The Car console and editor model pickers say what each model was trained on (`map_hash` or
  `junction` from its sidecar json): this map, a different map, the junction or unknown; matching models come first
  and a plain warning shows for a mismatch, which is still allowed. The drone pilot choice said drone training was not
  available yet and that an autopilot flies it (reworded in 12). After an attempt ends the status line says what happened and what
  comes next. Final check (`scripts/final_check.py`, 2026-12-15, on commit c461c01): app, demo, custom, model, train
  and drone checks and `pytest -q` all PASS.
- 12 drone learner (2026-12-15): a goal-only drone trained in phases, built and smoke-tested, **not trained**.
  Final check on commit 9a2389f: the first run failed one test (`test_server_custom.py::
  test_oversize_content_type_method_and_route`, connection aborted; it passes 5 of 5 alone, see Known issues), the
  second run passed every step (app, demo, custom, model, train, drone checks and `pytest -q`).
  `scripts/benchmark_drone.py` (numbers under "How to run"); `DroneGoalSource` (`drone/stages.py`); the `drone`
  curriculum (stages a, b, c, d1, d2, d3, e, f; see `DroneEnv`); `DroneEnv` takes reset option `stage` and reports
  `info["stage"]`; `scripts/train_drone.py` (train_goal.py's structure plus `--max-hours`, `--start-stage`,
  `--init-from`; 4 workers); `scripts/evaluate_drone.py --model` (the model beside the autopilot and random, and on
  stages b, d1, d2); `docs/DRONE_TRAINING.md` (the plan the owner runs). In the app: Who flies? offers a model only
  when its sidecar says `env_id` `Synthax-Drone-v0` with the matching `obs_dim`, labelled with the stage it reached
  (none: "A trained model (no drone model trained yet)"); the Drone screen has Keep trying (next seed, attempt
  tally, as on the Car screen). The training screen stays car only (adding the drone there was more than a small
  change). 3-minute smoke run (seed 0, 4 workers): a -> b -> c -> d1 in 278,528 steps, with a hover phase (up to
  92% timeouts) between about 50,000 and 150,000 steps that it left by itself; the reward was not changed.
- 13 drone training in the app (2026-12-16): the app is now the way to train the drone (the commands stay as an
  advanced option). The Drone screen has **Train a drone** (dialog: Quick try about 10 minutes = 900,000 steps,
  Proper about 1 hour = 5,500,000, Long a few hours = 15,000,000; estimates from the measured 1,550 steps/s) and,
  while a run is known, a training block: the phase ladder a to f with the current one marked, success in the
  current phase, attempts (curriculum episodes), time left (an estimate) and Stop and keep what it learned. The
  server launches `scripts/train_drone.py` as run kind `drone` (`/api/train/drone/start`, `/api/train/drone/progress`,
  stop through `/api/train/stop` and the run's STOP file; same one-run-at-a-time rule as the car; car runs start,
  stop and report as before). When a run this page saw training ends with a model, Who flies? reloads and lists it
  with its phase ("reached phase d1"), and the block says "Finished. Reached phase d1."; the pilot is not switched
  (a run stopped early exports a model that cannot take off yet; switching to it left the drone on the floor).
  Keep trying on the Drone screen now starts ticked for every pilot (autopilot, random, models); the Car screen
  keeps its per-driver default. App smoke run (real script, 108 s, then Stop): 133,376 steps, still in phase a,
  saved, exported and listed under Who flies?; no full training.
- 13 watch it learn (2026-12-16): pressing Start training turns the Drone screen into "Watching the learner".
  **The 3D drone is a sample of the current policy; the real training attempts run headless in the background**, and
  the counter ("Attempt 1,257", from `progress.jsonl`) is theirs, not the screen's ("Watching attempt N"). The
  watched drone flies the run's newest `latest.npz` (now rewritten every 16,384 steps) in the current phase's world,
  with the exploration noise the learner practises with (`action_std` in the file): without it an early learner's
  mean action never leaves the floor. A finished run's `latest.npz` has no noise. Over the view: the phase ladder,
  a 2 s "Phase c unlocked" banner, success in the phase, trails of the last 40 attempts (green, red with a cross,
  grey). Speed is Normal, Fast (4x) or Super fast (20x) with the rate measured (19x on the owner's laptop, also
  while training). The training block has a Watch row (Untrained, Phase b ..., Newest); it exists for a run started
  in this app session only. Early in a run the learner mostly stays on the floor (its own attempts were about 90%
  timeouts from about 45 s to 3 minutes: it first learns that staying down cannot crash), and the screen shows
  that. Browser check with a short real run and a stand-in run; no full training, and no trained drone is claimed.

**Running or pending**
- 12 drone learner: the full training (Train a drone, Long, on the Drone screen, or `docs/DRONE_TRAINING.md`), then its evaluation on seeds 60000 to 60099.
- 03a full trainings of the goal-only learner on Narrow gap and the junction (commands under "How to run"), or from
  the app's Train a bot.
- Phase 7 Stage 7C: train `car_a_v1` and evaluate it. Not done; needs an idle CPU after Phase 5.
- After Stage E: register `Synthax-Scene-v0` in `src/synthax/__init__.py`, add README, ROADMAP and PROGRESS entries
  (Phase 6 consolidation).

**Plan to the 15 December submission**
1. 01 app shell: done.
2. 02 Custom map editor, path follower, multiple bots at the junction: done.
3. 03 Blank learner with staged training and a live training view: 03a (environment, curriculum, training,
   evaluation) and 03b (training view, learning journey, trained bots in blank slots) done.
4. 04 Minimal drone: done.
5. 05 Phase 5 verdict, README, demo script (`docs/DEMO.md`), `scripts/final_check.py` (all checks and `pytest -q`
   passed on 2026-12-06): done. Freeze on 13 December.

**Next ideas (not done)**: a learner that generalises across maps; training several learners
together; Stage 7C.

## Frozen zone (lifted 2026-12-05)
The Phase 5 results are in, so the freeze on Phases 1 to 5 code is lifted. The results come from tag
`phase5-results`; check out that tag to reproduce them. It covered: `src/synthax/engine`, `src/synthax/env`,
`src/synthax/actuators`, `src/synthax/randomization`, `src/synthax/sensors`, `src/synthax/oracle`, `src/synthax/eval`,
`scripts/train.py`, `scripts/evaluate_*.py`, `scripts/run_phase5_training.py`, `pyproject.toml`. `runs/` holds the
training runs, models and `worlds.json` results: do not touch it.

## Repository map
### `src/synthax`
- `__init__.py`: version 0.1.0; registers `Synthax-v0`.
- `app/__main__.py`: `python -m synthax.app` (`main`, `open_window`, `find_browser`): the server in a thread and a
  pywebview window (lazy, optional), else a chromeless Edge or Chrome `--app` window, else the printed address.

**Engine side (Phases 1 to 5)**
- `engine/world.py`: `World` (one PyBullet DIRECT client; `load`, `drive` kinematic, `drive_force` tyre forces, `push`,
  `step`, `raycast`), `RobotParams(mass, lateral_friction)`.
- `engine/levels.py`: `Level`, `generate_level(seed, arena_size, n_obstacles, ensure_solvable)`.
- `engine/grid.py`: `occupancy_grid`, `find_path` (8-connected A*), `plan_level`.
- `engine/geometry.py`: `Box`, `Pose2D`.
- `env/synthax_env.py`: `EnvConfig`, `SynthaxEnv`.
- `actuators/wheels.py`: `DelayLine`, `Backlash`. `actuators/hidden.py`: `HiddenEffects` (wind, vibration).
- `randomization/registry.py`: `ParamSpec`, `default_registry` (7 parameters).
- `randomization/sampler.py`: `DomainParams`, `RandomizationConfig`, `ParamSampler`.
- `randomization/guard.py`: `check` (analytic rules, optional physics probe).
- `sensors/lidar.py`: `corrupt_lidar` (noise, then dropout).
- `oracle/policy.py`: `plan_path`, `OraclePolicy` (A*, shortcut, pure pursuit).
- `eval/worlds.py`: `world_config`, `WORLDS` (D, R, E, HRP), `CURVE_K`, `HRP_EFFECTS`.
- `eval/stats.py`: `wilson`, `reality_gap`, `extrapolation_auc`, `permutation_p`, `cliffs_delta`, bootstrap.
- `eval/report.py`: `model_metrics`, `compare`, `build_report`, `render`.

**`scene/` (pure data; only `convert` and `raster` import PyBullet)**
- `schema.py`: frozen format v1 dataclasses (`Scene`, `Obstacle`, `ActorSpec`, ...), `SceneError`.
- `io.py`: `load_scene`, `dump_scene`, `validate_scene`, `scene_hash`.
- `__main__.py`: CLI `validate`, `hash`, `from-level`, `from-image`.
- `convert.py`: `level_to_scene`, `scene_to_level`. `raster.py`: `occupancy_grid`, `plan_route`.
- `stats.py`: `scene_stats`. `diff.py`: `diff_scenes`. `ascii_preview.py`: `render_ascii`.
- `svg_export.py`: `scene_to_svg`, `export_svg`.
- `imaging/png.py`: `read_png`, `write_png`. `imaging/mask.py`: Otsu `obstacle_mask`, `open_mask`.
- `imaging/components.py`: `label_components`. `imaging/rects.py`: `component_rectangles`.
- `imaging/markers.py`: `find_markers` (green start, red goal). `imaging/fromimage.py`: `scene_from_image`.
- `scenarios/junction.py`: `generate_junction`, `JunctionConfig`, `add_extra_bots` (extra bots `extra1..4` in the
  free start slots; their drivers in `metadata["extra_bots"]`).
- `custom.py`: custom map documents (map editor format): `check_document` (errors with `where`), `build_scene`,
  `CustomError`; limits 4 to 30 m, 60 obstacles, 50 route points, 4 bots. The route is optional; an unreachable goal
  (A* on the occupancy grid, obstacles grown by `CAR_CLEARANCE` 0.2 m) is an error at `goal`.
- `scenarios/lane_change.py`: `generate_lane_change`. `scenarios/parking_lot.py`: `generate_parking_lot`.

**`sim/`**
- `__init__.py`: registers `Synthax-Scene-v0`, `Synthax-Junction-v0`, `Synthax-Goal-v0` and `Synthax-Drone-v0`.
- `scene_world.py`: `SceneWorld` (`load`, `actuate`, `step`, `raycast`, `contacts`, `despawn`, `snapshot`).
- `scene_env.py`: `SceneEnv`, `FixedSceneSource`, `LevelSceneSource`, `as_scene_source`.
- `car_env.py`: `CarSceneEnv`, `JunctionSource` (`extra_bots`), `junction_config` (40 s timeout).
- `path_follower.py`: `PathFollower` (pure pursuit along a route, slows for bends, stops for obstacles its 15 rays
  see on the route ahead), `EgoPathFollower` (driver on the `ego_route` path).
- `junction_bots.py`: `DrivenBot` (extra bot with driver `path`, `blank` or `model:<id>`), `bot_observation` (the
  `JunctionEnv` observation from a bot's seat, without noise).
- `junction_env.py`: `JunctionEnv`.
- `goal_env.py`: `GoalEnv` (goal-only car), `CustomSource` (custom map document with seeded jitter, `map_hash`,
  curriculum `stage`), `JunctionGoalSource` (traffic level from the stage).
- `goal_seat.py`: `GoalDriver` (a `Synthax-Goal-v0` model driving the ego or, with `for_bot`, a junction bot whose
  goal is the end of its route; builds `GoalEnv`'s observation without editing it), `goal_dims`, `goal_problem`.
- `oracle.py`: `SceneOracle`, `plan_scene_path`. `junction_oracle.py`: `JunctionOracle`.
- `trace.py`: `TraceRecorder`, `load_trace`. `trace_tools.py`: `summarize_trace`, `trace_to_csv`.
- `vehicles/base.py`: `Vehicle`, `register_vehicle`, `make_vehicle`. `vehicles/tyre.py`: `tyre_force_step`,
  `body_state`. `vehicles/diffdrive.py`: `DiffDriveVehicle`. `vehicles/car.py`: `CarVehicle`.
- `actors/base.py`: `Actor`, `WorldView`, `register_actor`, `make_actor`. `actors/scripted.py`: `Stationary`,
  `ConstantVelocity`, `WaypointFollower`. `actors/policy.py`: `PolicyActor`, `register_policy`. `actors/traffic.py`:
  `TrafficCar`, `Track`, `SpeedController`.

**`models/` (bring your own model)**
- `adapter.py`: `ModelAdapter`, `ModelError`, `validate_manifest`, `checked_action`.
- `numpy_mlp.py`: `NumpyMLP`, `read_npz`, `load_mlp`, `load_mlp_bytes`.
- `registry.py`: `ModelRegistry` (ids `npz:<stem>`, `run:<run>/latest` and `run:<run>/NN_label` from `runs/`
  listings; npz entries carry their `.json` `record` (`RECORD_KEYS`, `env_id` and `obs_dim` included for the drone
  picker), which can hold `map_hash` or `map: junction` for the pickers' map
  check; `latest(run)` gives a run's newest `latest.npz` and its steps), `check_compatible`, `env_dims`, `read_record`,
  `model_problem`.
- `builtin.py`: `OracleModel`, `RandomModel`, `ZeroModel`, `PathModel` (`path`, the path follower as expert).
  `PROBLEMS` says when a built-in does not fit. `policy_file.py`: `PolicyFile` (timeout guard).
- `sb3_export.py`: `export_ppo` (SB3 PPO zip to `NumpyMLP`).

**`drone/` (beside the car code; the learner trains through `scripts/train_drone.py`)**
- `world.py`: `DroneWorld` (own DIRECT client, 240 Hz with 8 substeps per 30 Hz step; floor, arena walls and ceiling,
  boxes; action `(thrust, roll rate, pitch rate, yaw rate)` in [-1, 1], thrust 0 = hover; `state`, `snapshot`,
  `contacts`, `collision` (the floor only after take-off), `raycast`), `Box3`, `DroneState`.
- `scenes.py`: `DroneScene`, `obstacle_field(seed, density)`, `tunnel(seed)`, `SCENES`, `make_scene`, `validate`,
  `to_dict`, `scene_hash`, `occupancy`, `reachable` (every scene is checked to have a free way through).
- `autopilot.py`: `Autopilot(scene)` (`act(state)`, `status`, `path`, `waypoints`, `speeds`, `gaps`), `astar`,
  `box_distance`.
- `env.py`: `DroneEnv(scene)`: name, `DroneScene` or a source with `scene(level_seed)`; `clearance()`, `set_stage`.
- `stages.py`: `DroneGoalSource(stage)` (a stage scene per level seed from `obstacle_field` or `tunnel`), `check_stage`
  (exact keys, a drone stage name), `FULL_STAGE` (None: `field_easy` as shipped).

**`train/` (pure Python, no torch)**
- `curriculum.py`: `Curriculum` (kinds `custom`, `junction`, `drone`; stages, rolling-success promotion, never
  back, `reset_options`, `save`/`load`), `STAGES`, `CLOSE_GOAL`, `WINDOW` 100, `THRESHOLD` 0.7.
- `progress.py`: `summarize` (a run's `progress.jsonl`: curve of at most 500 points, stage changes, stage in plain
  words, steps per second, time left), `stage_text`, `read_lines`.

**`server/`**
- `__main__.py`: CLI, `export-html` subcommand.
- `http_server.py`: `SimServer`, `Handler`, `ApiError`, `serve_in_thread`.
- `session.py`: `SimSession`, `JunctionSpec`, `make_env`. `controls.py`: `parse_command`, `apply_command`.
- `drivers.py`: `make_driver`, `driver_status`, `follow_run_driver` (`model:run:<run>`, resolved at every reset). `frames.py`: `make_frame`, `scene_payload`, `overlays`,
  `detect_objects`, `clearance`.
- `library.py`: `SceneLibrary`, `GENERATORS`. `uploads.py`: `scene_from_upload`.
- `custom_maps.py`: `CustomMaps` (saved custom maps in `custom_maps/`, names `<slug>-<8 hex>.json`, at most 200),
  `MapError`, `file_name`.
- `demo.py`: `load_playlist`, `validate_playlist`. `export.py`: `export_html` (offline replay page).
- `evaljobs.py`: `EvalJobs`, `Job`, `parse_spec`, `run_episode`, `paired`, `exact_p`, `AutopilotModel` (the drone
  autopilot as the model `autopilot`).
- `drone_session.py`: `DroneSession` (scene `drone`, `params` `{"scene"}`, seed = level seed), `drone_spec`,
  `drone_driver`, `drone_frame`, `drone_status`; `FollowRun` (`model:run:<run>` and `model:run:<run>/NN_label`: the
  model and the phase's world at every reset, `Waiting` before the first `latest.npz`, `Practising` when the file
  carries `action_std`).
- `training.py`: `TrainLauncher` (one subprocess at a time: `scripts/train_junction.py`, `scripts/train_goal.py`
  with `goal_request`'s whitelisted keys into `runs/app-<map slug>-<YYYYmmdd-HHMMSS>`, or `scripts/train_drone.py`
  (`start_drone`, `drone_request`: `total_timesteps`, `seed`) into `runs/app-drone-<YYYYmmdd-HHMMSS>` with
  `--models-dir` the server's models folder; goal and drone runs stop by their STOP file, a drone run still starting
  up (no run folder yet) is ended at once), `goal_request`, `drone_request`, `run_name`.
- `static/`: the browser client (see "Client modules").

### Other folders
- `scripts/train.py`: PPO training (`TrainConfig`, `Validation`). `evaluate_policy.py`: one model on nominal levels.
  `evaluate_worlds.py`: one model in all worlds and the curve.
- `scripts/run_phase5_training.py`: the nine Phase 5 runs. `phase5_report.py`: A against B report card.
- `scripts/benchmark.py`: throughput. `corner_sweep.py`: parameter-box stability. `solvability_report.py`: oracle
  success rate.
- `scripts/train_junction.py`, `evaluate_junction.py`, `run_junction_oracle.py`: junction training, evaluation, oracle
  report. `junction_fingerprint.py`: behaviour digest and speed.
- `scripts/train_goal.py`, `evaluate_goal.py`: goal-only learner training (curriculum, `progress.jsonl`, STOP file,
  export to `models/<run>.npz` and `<run>.json`) and evaluation against random, zero and expert baselines.
- `scripts/scene_demo.py`: oracle drive with crossing actors. `validate_scenes.py`: check a scene folder.
  `trace_summary.py`: summarise a trace. `find_demo_seeds.py`: build the demo playlist.
- `scripts/export_model.py`: SB3 to `.npz`. `model_check.py`: end-to-end model check on a real server. `custom_check.py`:
  end-to-end custom map check (load, 200 path-follower steps). `demo_check.py`:
  end-to-end demo data check. `app_check.py`: starts the app with `--no-window` and fetches the page and every asset.
  `train_check.py`: a fake goal training run through the API (start, progress, milestones, stop), then 100 steps of
  its final milestone in a session. `drone_check.py`: an autopilot flight of up to 600 steps through the API. `final_check.py`: runs all of these and
  `pytest -q`, prints a pass or fail table.
- `scripts/evaluate_drone.py`: the autopilot and random on drone scenes, rates with Wilson intervals; `--model
  X.npz` adds a trained model (through the registry and `run_episode`) on the scenes and on `--stages` (default b,
  d1, d2).
- `scripts/benchmark_drone.py`: drone env steps per second, one env and SubprocVecEnv workers.
- `scripts/train_drone.py`: drone learner training (`train_goal.py`'s files and STOP, plus `--max-hours`,
  `--start-stage`, `--init-from`, `--models-dir`), export to `models/<run>.npz` and `<run>.json` (`env_id`, `obs_dim`, `seed`,
  `steps`, `stage`, `stage_success`, `start_stage`, `init_from`). `latest.npz` is rewritten every 16,384 steps and
  at checkpoints; it and the milestones carry `action_std` until the run ends. Plan: `docs/DRONE_TRAINING.md`.
- `scenes/`: `corridor.json`, `two_rooms.json`, `level_seed_7.json`, `demo/demo_playlist.json`.
- `models/`: local `.npz` models and uploads (contents git-ignored).
- `custom_maps/`: saved custom maps (contents git-ignored by its own `.gitignore`).
- `tests/`: flat `test_*.py` files; `server_helpers.py` (`Live`: real server on a free port); `golden_phase2.json`,
  `layout_hashes.json`, `scene_hashes.json` (recorded hashes; do not re-record to make a test pass);
  `tests/js/*.test.mjs` with `fakectx.mjs`, `junction_frame.json` (a level 3 junction scene and frame) and
  `drone_frame.json` (a dense field and a tunnel in flight).
- `docs/`: `app.md` (the desktop app), `evaluation.md` (approved Phase 5 definitions), `seeds.md`, `seeds_scenes.md`, `scene_format.md`,
  `scene_platform.md`, `junction.md`, `junction_oracle.md`, `training_log.md`, `model_a.md`/`.json`, `solvability*.md`,
  `benchmarks.md`, `report.md`/`.json` (Phase 5 result), `PROGRESS.md`,
  `DEMO.md` (demo script), `DRONE_TRAINING.md` (drone training plan).
- Root: `README.md`, `ROADMAP.md`, `SYNOPSIS.md`, `run.bat` (double-click launcher), `tasks.ps1`, `pyproject.toml`,
  `.github/workflows/ci.yml`.

## Environments
| Id | Registered by | Class | Episode limit |
| --- | --- | --- | --- |
| `Synthax-v0` | `import synthax` | `SynthaxEnv(config)` | 900 steps (30 s) |
| `Synthax-Scene-v0` | `import synthax.sim` | `SceneEnv(scene_source, config)` | 900 steps |
| `Synthax-Junction-v0` | `import synthax.sim` | `JunctionEnv(traffic_level, drive_side, perception, config)` | 1200 steps (40 s) |
| `Synthax-Goal-v0` | `import synthax.sim` | `GoalEnv(scene_source, config, tracks)` | 10 s + 3 s per metre start to goal |
| `Synthax-Drone-v0` | `import synthax.sim` | `DroneEnv(scene)` | 10 s + 2 s per metre start to goal |
| not registered | construct directly | `CarSceneEnv(scene_source, config)` | `EnvConfig` (30 s unless `junction_config()`) |

No `max_episode_steps` is registered; each env truncates itself. Physics 240 Hz, control 30 Hz.

**`EnvConfig` defaults**: wheel radius 0.05 m, track 0.3 m, wheel speed 20 rad/s (1.0 m/s, 6.67 rad/s yaw), arena 10 m,
6 obstacles, 16 LiDAR beams of 6 m, goal radius 0.4 m, progress 1.0, time penalty 0.01, collision 10, goal bonus 10,
`randomization=None`, `hidden_effects=None`.

### `SynthaxEnv` and `SceneEnv`
Action `Box(-1, 1, (2,))`: left and right wheel speed. Pipeline: clip, delay, backlash, vibration (HRP), wheel speed to
forward speed and yaw rate with the real wheel radius, tyre force.

Observation, 23 float32 values:

| Index | Value | Scaling |
| --- | --- | --- |
| 0-15 | LiDAR (with noise and dropout) | / 6 m |
| 16 | straight-line goal distance | / arena diagonal (`SceneEnv`: bounds diagonal) |
| 17, 18 | sin, cos of goal bearing in the robot frame | none |
| 19 | forward speed | / 1.0 m/s |
| 20 | yaw rate | / 6.67 rad/s |
| 21, 22 | previous action | none |

Beam i points at -180 + 24i degrees (left positive). Beams 0 and 15 both point backwards and none points exactly
forward. Distances are from the robot centre.

Reward: progress toward the goal - 0.01 - 10 on collision + 10 on success. Terminated on success or contact; truncated
at the step limit. Reset options: `level_seed`, `params`. `info`: `level_seed`, `success`, `collided`,
`distance_to_goal`, `episode_steps`, `domain_params`, `param_rejections`; `SceneEnv` adds `collided_with` (None,
`"wall"` or an actor id) and `actor_collisions`.

`SceneEnv` takes a `Scene`, a scene path or any object with `scene(level_seed)`. The first scene fixes the ego type and
spaces. It ignores `arena_size`, `n_obstacles`, `goal_radius`. Subclass hooks: `_observation_space`, `_ego_overrides`,
`_physical_command`, `_collided`, `_reward`, `_episode_end`, `_goal_distance`, `_observation`, `_info`.

`SynthaxEnv` and `SceneEnv` behave exactly alike on level scenes (`tests/test_sim_parity.py`).

### `CarSceneEnv`
Car ego only. Action `(steer, throttle)` goes to the car after delay, backlash and vibration. Domain parameters set
`mass`, `lateral_friction`, `speed_scale`. Car actors with a `waypoints` behaviour become `TrafficCar`, `stationary` ones
stay parked; extra junction bots become `TrafficCar` (driver `oracle`) or `DrivenBot`.
Observation, reward and end are `SceneEnv`'s. Adds `info["min_clearance"]`.

### `JunctionEnv`
`traffic_level` 0 to 3 or a tuple (default `(0, 1, 2)`, picked by `level_seed % len`); `drive_side` `left` (default) or
`right`; `perception` `lidar`, `tracks` or `lidar+tracks` (default); `extra_bots` (driver names, default none: the
ego's scene and behaviour are unchanged). Action `(steer, throttle)`. Observation, all in
[-1, 1], size 39 (`lidar+tracks`), 27 (`lidar`) or 23 (`tracks`); a missing block is removed, not zeroed:

| Block (39-value order) | Size | Scaling |
| --- | --- | --- |
| LiDAR | 16 | / 6 m |
| cross-track error (positive left) | 1 | / 1 m |
| heading error | 1 | / pi |
| route fraction left | 1 | none |
| intent one-hot: straight, left, right | 3 | none |
| speed, yaw rate, steering angle | 3 | / 1.5 m/s, / 2.89 rad/s, / 30 deg |
| previous action | 2 | none |
| 3 nearest bots: rel x, y, vx, vy (ego frame) | 12 | position / 6 m, velocity / 3 m/s |

Reward: route progress (m, never backwards) - 0.01 - 10 on collision + 10 on success. Success within 0.4 m of the goal;
any contact terminates; 40 s truncates. `info` adds `traffic_level`, `intent`, `min_clearance`. Rules, traffic and
oracle: `docs/junction.md`.

### `GoalEnv`
A `CarSceneEnv` on any car scene (custom maps through `CustomSource`, the junction through `JunctionGoalSource`, a
scene or path). It never reads the scene's paths or route metadata. Action `(steer, throttle)`. Observation in
[-1, 1], 24 values, 36 with `tracks` (default: when the scene of level seed 0 has actors):

| Block | Size | Scaling |
| --- | --- | --- |
| LiDAR (noise and dropout as `JunctionEnv`) | 16 | / 6 m |
| sin, cos of the goal bearing (ego frame) | 2 | none |
| straight-line goal distance | 1 | tanh(d / 5 m) |
| speed, yaw rate, steering angle | 3 | / 1.5 m/s, / 2.89 rad/s, / 30 deg |
| previous action | 2 | none |
| 3 nearest actors (with `tracks`) | 12 | as `JunctionEnv` |

Reward `SceneEnv`'s (straight-line progress - 0.01 - 10 on collision + 10 on success). Any contact, the map boundary
included, terminates; the timeout is 10 s + 3 s per metre of start-to-goal distance. Reset option `stage` (a
curriculum stage or None) goes to the source and stays until changed; `set_stage(stage)` does the same (the training
script uses it through `env_method`, because vector envs reset without options). `info` adds `stage` and `max_steps`.
Curriculum stages: custom maps a (goal 2 m, no obstacles), b (full distance), c1, c2, c3 (a third, two thirds, all
obstacles, a seeded subset), d (full map with 0.1 m / 0.1 rad jitter); junction a to d = traffic levels 0 to 3.
Promotion when 70% of the stage's last 100 episodes succeed.

### `DroneEnv`
Goal-only: the observation (33 values in [-1, 1]) has 20 rays (16 level in the heading frame, up, down, 45 deg up and
down ahead; / 5 m), the goal direction in the body frame (3), tanh(distance / 5 m), body velocity / 3 m/s (3), roll
and pitch / (pi/2) and the previous action (4); never the autopilot's path. Reward progress - 0.01 - 10 on a crash + 10
inside the 0.4 m goal ball. The level seed (reset option `level_seed`) picks the scene. Reset option `stage` (a drone
curriculum stage or None) goes to a source with `set_stage` (`DroneGoalSource`) and stays until changed; a bad
stage name or key raises `DroneSceneError`, a named scene raises `ValueError`. `info`: `level_seed`, `scene_hash`,
`success`, `collided`, `collided_with` (`floor`, `arena` or a box id), `distance_to_goal`, `episode_steps`,
`max_steps`, `stage` (name or None).

Drone curriculum (`STAGES["drone"]`, read by `DroneGoalSource`; same promotion rule as the car):

| Stage | Scene | Boxes kept | Goal |
| --- | --- | --- | --- |
| a | `field_easy` generator, empty | 0 | 2 m away horizontally, height kept |
| b | the same, empty | 0 | the generator's goal (14 m) |
| c | the same, empty | 0 | seeded height 0.5 to 2.5 m and sideways position (1 m from the walls) |
| d1, d2, d3 | `field_easy` | a seeded third, two thirds, all | the generator's goal |
| e | `field_dense` | all | the generator's goal |
| f | `tunnel` | all (the walls always) | the generator's goal |

d3, e and f give exactly the shipped scenes (same `scene_hash`). Dropped boxes never close the free corridor; a
jittered goal is redrawn (up to 20 times) until the scene validates and stays reachable for a 0.5 m body.

## Randomization, RNG streams and seeds
| Parameter | Nominal | Training (k = 1) | Hard limits |
| --- | --- | --- | --- |
| `mass` kg (log-uniform) | 1.0 | 0.5 to 2.0 | 0.2 to 5.0 |
| `lateral_friction` | 0.8 | 0.4 to 1.2 | 0.1 to 1.5 |
| `wheel_radius` m | 0.05 | 0.045 to 0.055 | 0.04 to 0.06 |
| `command_delay_steps` | 0 | 0 to 2 | 0 to 4 |
| `backlash` | 0 | 0 to 0.06 | 0 to 0.15 |
| `lidar_noise_std` m | 0 | 0 to 0.05 | 0 to 0.15 |
| `lidar_dropout` | 0 | 0 to 0.10 | 0 to 0.30 |

Worlds: D nominal, R k = 1, E k = 3, HRP nominal plus `HiddenEffects(0.25, 0.5, 5.0, 0.15)`.

| Stream | Derivation | Draws |
| --- | --- | --- |
| level | `env.np_random` (seed n) | next level seed, only without `options["level_seed"]` |
| parameters | `SeedSequence(n).spawn(...)` child 0 | `DomainParams` per reset, then the noise seed |
| hidden effects | child 1 | wind per episode, vibration per step |
| actor | child 2 (`SceneEnv` only) | passed to actors; no built-in actor draws from it |
| sensor noise | `default_rng(noise_seed)`, new per episode | LiDAR, then junction track noise |

`SynthaxEnv` spawns 2 children, `SceneEnv` 3; children 0 and 1 are identical. `reset(seed=n)` rebuilds the streams,
`reset()` continues them. Level layout, junction intent, lane change and parking lot use `default_rng(level_seed)`;
junction bots use `default_rng([level_seed, traffic_level])`.

Level seeds: 0-999 development; 10000-10999 held-out (used once for Model A); 20000-20099 training validation;
30000-30999 Phase 5 final evaluation only; 40000-40999 scenes and junction: development; 50000-50099 scenes and
junction: validation; 60000-60999 scenes and junction: held-out; 100000 and above reserved. Never tune on held-out or
evaluation seeds. Evaluation uses environment seed = level seed so models face identical episodes.

## Scene format v1 (`docs/scene_format.md`)
- Metres and radians; x right, y up, yaw counter-clockwise from +x.
- Required: `format` = `"synthax-scene"`, `version` = 1, `bounds` `{min, max, walls}`, `ego` `{vehicle: {type, params?},
  pose: [x, y, yaw], goal: {position, radius}}`.
- Optional: `name`, `description`, `obstacles`, `actors`, `paths`, `metadata`.
- Obstacle: `id`, `shape` `box` (`half_extents`, `yaw?`) or `cylinder` (`radius`), `center`, `height?` (0.5), `tag?`.
  Walls (0.3 thick, outside the bounds) are generated, not stored.
- Actor: `id`, `vehicle`, `pose`, `behavior`: `stationary`; `constant_velocity` (`speed`, `start_delay`); `waypoints`
  (`points`, `speed`, `loop`, `on_finish` stop|despawn, `start_delay`, `follow_gap`); `policy` (`name`).
- Path: `{id, kind: lane|route, points, width}`; informational.
- Strict: unknown or duplicate keys, NaN, bad sizes, shared ids, points outside the bounds, and poses or goals inside
  obstacles are errors. A new field needs a version bump.
- Canonical form: sorted keys, compact; `scene_hash` is its SHA-256.

## Vehicles, actors, oracles
| Vehicle | Half-extents (m) | Parameters | Command |
| --- | --- | --- | --- |
| `diffdrive` | 0.2, 0.15, 0.05 | `mass` 1.0, `lateral_friction` 0.8 | forward m/s, yaw rate rad/s |
| `car` | 0.25, 0.12, 0.05 | `mass` 1.2, `lateral_friction` 0.8, `speed_scale` 1.0 | steer, throttle in [-1, 1] |

Car: wheelbase 0.30 m, steering 30 deg at 3 rad/s, 0 to 1.5 m/s, +2 / -4 m/s^2, no reverse. `pedestrian` and `drone`
validate but raise `NotImplementedError` in the simulator. Actors: `stationary`, `constant_velocity`, `waypoints`,
`policy` (registered callable, diffdrive); `TrafficCar` is used by `CarSceneEnv` only. `SceneOracle` (diffdrive, ignores
actors) and `JunctionOracle` (car; phases approach, wait, go) read privileged state.

## Drivers and sessions
- Drivers: `zero`, `random`, `oracle` (junction or scene oracle by ego type), `path` (path follower on the
  `ego_route` path), `policy:<path.zip>` (SB3, needs `--policies`), `model:<id>` (registry model).
- `driver_status` text exists for the junction oracle and the path follower, and says `model after N steps` for a
  followed run.
- `model:run:<run>` follows a training run: at every reset the newest `runs/<run>/latest.npz` is loaded, so a run that
  is still training improves between attempts. The run id is checked against the run folders (no path is built from
  it), only `latest.npz` is read, and a bad id or a run with no `latest.npz` yet is refused in plain words.
  On the drone a run with no `latest.npz` yet is accepted and waits (nothing flies) until it appears.
- Extra bots with a `model:` driver get their policy from the session at every reset; a model error stops that bot
  only (its status says so). Frames list them in `bots` (`id`, `driver`, `status`, `active`) and carry `driver` on
  their `vehicles` and `objects` entries.
- Sessions start paused. Real-time stepping happens only inside the SSE stream loop; `step` commands run at once. A
  `ModelError` pauses the session and sets `driver_error`.
- Scene ids: `file:<stem>`, `level` (`seed`), `junction` (`seed` 40000, `traffic_level` 1, `drive_side` left,
  `extra_bots` [] of `oracle`, `path`, `blank`, `model:<id>`; too few free start slots answers 400),
  `upload:<hex>` (memory only), `drone` (`params` `{"scene": "field_easy" | "field_dense" | "tunnel"}`, the seed is
  the level seed; drivers `autopilot`, `random`, `zero`, `model:<id>` when the model fits the drone).
- Limits: 8 sessions, 600 s idle reap (checked on requests), JSON body 2 MiB, model upload 20 MiB (64 MiB unpacked), PNG
  plan 1024x1024 pixels in total, 32 uploaded scenes, speed 0.1 to 20, one eval job or one training run at a time, 4
  models and 200 episodes per job. Unknown session, job, map, model and run ids answer 404 (scene ids and bad values
  400); error text is clipped to 300 characters; the cap holds under simultaneous creates; a saved map over 256 KiB or
  not valid JSON is a damaged file: the list still loads and opening it answers 400.

## HTTP API (`server/http_server.py`)
| Method and path | Does |
| --- | --- |
| GET `/`, `/index.html`, `/static/<file>`, `/static/js/<file>` | the client |
| GET `/api/scenes` | list file, generator and uploaded scenes |
| POST `/api/scenes` | upload scene JSON or a PNG plan |
| GET `/api/demo` | the demo playlist |
| POST `/api/sessions` | create (`scene`, `params`, `seed`, `driver`) |
| GET `/api/sessions/<id>` | id, scene and frame |
| DELETE `/api/sessions/<id>` | close |
| GET `/api/sessions/<id>/frame` | current frame |
| POST `/api/sessions/<id>/control` | one command: `play`, `pause`, `step`, `reset`, `speed`, `driver`, `traffic_level`, `seed` |
| GET `/api/sessions/<id>/stream` | SSE `frame` events, pings, `end` |
| GET `/api/sessions/<id>/trace` | download the trace JSON |
| GET `/api/models?scene=<id>` | models with compatibility for a scene (npz entries with their sidecar `record`, which can hold `map_hash`) |
| POST `/api/models/upload?filename=<n>.npz` | upload weights |
| POST `/api/eval` | start a batch evaluation job |
| GET `/api/eval/<id>` | progress, results, paired comparisons, episodes |
| POST `/api/eval/<id>/cancel` | cancel after the current episode |
| GET `/api/eval/<id>/episode?model=<id>&seed=<n>` | re-run one episode with its trace |
| POST `/api/custom/validate` | check a custom map document: `valid`, `errors` (`where`, `message`) |
| POST `/api/custom/load` | `document`, `driver` (default `path`), `seed`: a session on it (`scene_id` `upload:<hash>`) |
| GET `/api/custom/saved` | saved maps; `?file=<name>` one map's document |
| POST `/api/custom/saved` | save a valid document (201 `file`; 409 when 200 are saved) |
| POST `/api/train` | start junction training (`train_junction.py`) |
| POST `/api/train/start` | start a goal run: `map` (a saved map file) or `junction: true`, `total_timesteps` (10,000 to 20,000,000, default 800,000), `n_envs` (1 to 8, default 4), `seed`; 202 |
| GET `/api/train/status`, `/api/train/log` | status (`run`, `kind`, `map_name`, `running`, `stopping`, `returncode`) and log tail |
| GET `/api/train/progress` | the goal run's summary (`train/progress.py`), or `{"run": null}` |
| GET `/api/train/milestones` | the run's milestones as `run:` model ids, `latest`, and the journey's `scene`, `seed` 50000, `params` |
| POST `/api/train/drone/start` | start a drone run (`train_drone.py`): `total_timesteps` (10,000 to 20,000,000, default 900,000), `seed`; 202 |
| GET `/api/train/drone/progress` | the drone run's summary (`train/progress.py`, kind `drone`) with `running`, `stopping`, `returncode`, `phases`, `milestones` (as `run:<run>/NN_label`), `model` (`npz:<run>` once ended and exported) and `reached` (its stage), or `{"run": null}` |
| POST `/api/train/stop` | stop: a goal or drone run at its next check by its STOP file, others at once |

The `/api/train/*` routes answer 403 unless training is on: on in `python -m synthax.app` unless `--no-train`, off in
`python -m synthax.server` unless `--allow-train`.

Eval spec: `models`, `scene` or `map` (a saved map file; jitter 0.1, level seed = episode seed), `traffic_level`
(junction only), `episodes` (default 20), `seed_start`, `world` D|R|E. The first model is the reference in comparisons.
A drone scene is `drone:<name>` (world D only, level seed = episode seed) and adds the model `autopilot`.

Drone frames (`kind: "drone"`): `drone` (`position`, `attitude`, `velocity`, `speed`, `altitude`, `action`), `goal`,
`arena`, `boxes`, `path` (the autopilot's, thinned), `driver_status` and `hud` (`speed`, `altitude`, `goal_distance`,
`time`, `clearance`, `min_clearance`, `collided_with`, `success`, ...).

## Client modules (`server/static`)
`index.html` holds six screens behind hash routes (`#/home`, `#/car`, `#/drone`, `#/custom`, `#/train`,
`#/journey`), the top bar, the settings dialog and the Train a bot dialog. The Drone screen has its own canvas
`#drone-view`, camera buttons, readout and panel. The Car screen has two canvases (top-down `#view`, demo `#demo`), the camera chooser and the panel: the
simple console, then every older panel inside `<details id="advanced">`. `app.js` is a classic script (API calls,
top-down view, SSE, controls, scene builder, trace replay) and talks to the ES modules through `synthax:*` window
events (`scene`, `frame`, `trace`, `ready`, `load`, `command` (`attempt` carries Keep trying's next seed), `bots` (the Bots panel's drivers), `adopt` (the map
editor hands over its session), `stream` (the live stream opened or failed), `tries` (Keep trying's attempt number and tally, for the HUD),
`attempt-failed`, plus `screen` and `quality` from the
shell). Between modules: `train-open` (open the
Train a bot dialog with `{ document }` or `{ junction: true }`), `compare` (load two models into the compare view with
labels and a caption, and play) and `compare-done` (both sides finished). `style.css` holds one dark theme. Modules in
`static/js`:

`demoview.js` (entry point: demo view, replay, demo mode, keys, free-camera input, starts the dashboard and the
shell), `shell.js` (DOM glue: screens, home tiles, settings, the Car console, the Bots panel),
`drone3d.js` (the drone in pseudo-3D: floating boxes with undersides, the drone with arms and spinning rotor discs and
a floor shadow, the path as a glowing ribbon, the goal ring, see-through tunnel walls, height ticks on pillars, floor
grid; the drone's chase, cockpit, top-down and free cameras (chase and top-down follow without the car's look-ahead,
in playback time); the trails of finished attempts (40 kept, 60 points each); at most 1200 items), `droneconsole.js`
(the watching words and Watch row choices, the measured playback rate; scene cards, Who
flies? options (`isDroneModel`: a model whose sidecar record says `Synthax-Drone-v0` and its `obs_dim`, labelled
with the phase it reached), seed parsing, speeds, session request, status line with what comes next, readout,
Train a drone's durations, request, phase ladder and training block words), `droneview.js` (DOM of `#/drone`: its
own session and stream, controls, cameras, Keep trying through `keeptrying.js` with its own switch `#drone-keep`,
on for every pilot, and line `#drone-tries` (next seed, then play), the Train a drone dialog and training block
polled every second while the screen shows, watching the learner (`watch`: the run's driver, the overlay
`#drone-watch`, the Watch row), drawing loop while the screen shows),
`editor.js` (map editor state: tools' edits, snapping to 0.25 m, undo and redo, documents), `editorview.js` (the
`#/custom` screen: canvas view, pan and zoom, drawing, driver choice, Test it, Save / Open, Train a bot, errors in
plain words; the route is drawn only while the Route tool is in use, a waypoint is selected or has an error),
`connection.js` (when the header says the connection is lost),
`training.js` (durations, train request, times and steps in words, `watchDriver` (the driver Watch it now uses), learning-curve geometry and drawing,
colour checks), `journey.js` (milestone captions, pair sequencing, compare request, report card request),
`trainview.js` (DOM of the Train a bot dialog, `#/train` and `#/journey`), `presets.js` (the three
example maps), `router.js` (hash routes and
the screen registry; later work adds a screen with `registerScreen`), `home.js` (tile colours with contrast checks,
canvas icons), `keeptrying.js` (Keep trying logic: default per driver, how an attempt ended, the 1.5 s wait, next seed,
tally, stop and restart rules), `tryingview.js` (DOM of the Keep trying switch and attempt line, the restart timer),
`carconsole.js` (situations, drivers, speeds, plain-words status with the end-of-attempt text, the map check of the
model pickers, bot drivers, blank slots: trained bots newest
first or Train a new one),
`dashboard.js` (DOM code for models, upload, evaluation, compare, failed episodes), `compose.js` (draws one demo
picture: fog pass and horizon band), `drawlist.js` (depth-sorted draw lists, lit and tapered prisms, raised boxes, kerbs,
buildings and window rows), `look.js` (sun lighting and distance fog), `renderer.js` (Canvas 2D painting, fixed 1920x1080 or
1280x720 backing store, letterbox, quality modes Auto / High / Fast stored in `localStorage`, effects tier, asphalt
tile), `projection.js` (camera at any position, yaw, pitch and field of view; `lookAt`, `orbitCamera`,
`screenToGround`), `camera.js` (follow rig; chase, cockpit, bird's-eye and free cameras; vehicle picking; damped mode
blends), `vehicles.js` (car models: wheels, body, tapered cabin, lamps, contact shadow), `figures.js` (pedestrians and
poles), `annotations.js` (risk brackets and labels, sized by the backing pixel ratio), `overlays.js` (route ribbon,
stop line, conflict zone), `hud.js` (speed arc, intent arrow, gap, driver status, banner (with TIME OUT), Keep trying plate, extra bot rows), `theme.js` (palette, fog,
risk shapes, bot colours, contrast checks, reduced motion), `viewmode.js` (camera modes, keys 1 to 4, V cycle, split), `demo.js`
(demo playlist state machine), `replay.js` (trace to frames, event markers, player), `scrubber.js` (replay scrubber),
`objects.js` (JS copy of `detect_objects` for replays), `recorder.js` (PNG screenshot and WebM recording), `compare.js`
(A/B lock-step state machine), `models.js` (model badges, labels, upload pre-checks), `evalpanel.js` (eval request,
result rows, interval bar chart), `episodes.js` (failed-episode filtering and replay URL), `standalone.js` (entry
point of the exported offline replay page; chase, cockpit and bird's-eye; free falls back to chase).

**Performance**: `tests/js/perf.test.mjs` holds the junction draw-list build under 8 ms (median of 200; about 1.7 ms
measured) and at most 1200 items (about 600); `tests/js/drone3d.test.mjs` holds the same limits for the drone view
in all four cameras. The demo view draws only while the Car screen shows and the picture
changes; Auto quality drops effects first, then 720p.

## Model formats
- `.npz`: entries `manifest` (JSON text), `activation` (`tanh`|`relu`), `w0,b0 ... w{n-1},b{n-1}`; 1 to 16 layers, `w_i`
  shaped (inputs, outputs), last layer linear, output clipped to the bounds.
- Manifest keys, exactly: `name`, `env_id`, `source`, `obs_dim`, `action_dim`, `action_low`, `action_high`, `obs_norm`
  (null or `{mean, std, clip}`), `created` (ISO 8601). Optional `action_std` (the training's exploration noise,
  used only when a drone run is watched; `act` ignores it).
- Adapter: subclass `ModelAdapter`, set `metadata` and `action_dim`, implement `act(obs)` and optionally `reset()`. A
  factory is `(env, seed) -> adapter`.
- Registry ids: `oracle`, `random`, `zero`, `policy-file`, `npz:<stem>` (stem `[A-Za-z0-9_-]{1,64}`). Compatibility
  compares only `obs_dim` and `action_dim`.
- Policy file (`--policy-file FILE.py`): `act(obs)`, optional `reset()`, 1 s per call, never uploadable. One overrun
  disables it until restart.
- Export: `scripts/export_model.py MODEL.zip [--vecnormalize PKL] [--out X.npz]` (Tanh or ReLU `MlpPolicy`, flat Box
  spaces; needs the `train` extra).

## Conventions
- Style: `from __future__ import annotations`, full type hints, module docstrings, frozen dataclasses for plain data,
  named constants with units, lines up to about 120. No linter config. Core packages use relative imports; `scene` and
  `sim` use absolute `synthax.` imports.
- Runtime dependencies: standard library, numpy, pybullet, gymnasium. Anything else is optional and imported lazily;
  torch and Stable-Baselines3 never load by importing `synthax`.
- Determinism: every draw comes from a seeded `numpy.random.Generator`; no global RNG. Same seeds and actions give the
  same trajectory.
- Client: pure logic in ES modules, Canvas 2D only, no WebGL, no JS libraries, no network resources.
- Tests: one `test_*.py` per module or feature; torch, SB3 and scipy tests skip when missing. JS tests are
  `tests/js/*.test.mjs` (`node:test`), run by `tests/test_client_js.py` and skipped without `node`. Every module must
  import without a DOM and be reachable from `demoview.js` or `standalone.js`; every element id looked up must exist in
  `index.html`.
- Never mark a success criterion met unless a script or test measures it.

**Server and upload security** (keep all of these)

- Binds `127.0.0.1` only (no host flag, no authentication). `Host` must be `127.0.0.1:<port>` or `localhost:<port>`.
- Static files are looked up by exact name in a folder listing; no path joining from the URL.
- CSP on HTML (`default-src 'none'`, self-only scripts and styles), `nosniff`, `no-store`.
- JSON bodies need `application/json` and `Content-Length`, are size-limited, and reject NaN and duplicate keys.
- Models are weights only: parsed with `np.frombuffer`, never `np.load` or pickle; validated before saving under a
  server-chosen name.
- The API never runs uploaded code. `policy:` paths are confined to `--policies`; SB3 files are pickles, so that folder
  is trusted.
- Training is off in the server unless `--allow-train` and on in the desktop app unless `--no-train`; it starts
  without a shell from whitelisted keys (a saved map file from `custom_maps/` or the junction; steps, envs and seed
  within caps), one run at a time. Run models load only as `.npz` through `run:` ids found in folder listings.

## How to run
Python is the conda environment (PyBullet has no Windows wheel on PyPI):

```powershell
$PY = "C:\Users\mukhe\AppData\Roaming\mamba\envs\.conda\python.exe"
& $PY -m pytest -q
& $PY -m pytest tests/test_server_stream.py -q
node --test tests/js/replay.test.mjs
& $PY -m synthax.app                         # the desktop app (docs/app.md); --no-window, --port, --fullscreen
& $PY scripts/app_check.py                   # the app serves every route's assets
& $PY -m synthax.server                      # http://127.0.0.1:8000/
& $PY -m synthax.server export-html TRACE.json OUT.html
& $PY -m synthax.scene validate scenes/corridor.json
```

Server flags: `--port` (8000), `--scenes`, `--policies`, `--models`, `--policy-file`, `--allow-train`, `--verbose`. Run
scripts from the repository root; several defaults are relative.

In bash, `PY=/c/Users/mukhe/AppData/Roaming/mamba/envs/.conda/python.exe`. Rebuild the environment: `micromamba create
-n .conda -c conda-forge python=3.11 pybullet gymnasium numpy pytest`, then `$PY -m pip install -e . --no-deps`.
There is no `.venv/`; use the conda environment.

**One-click start (Windows)**: `run.bat` picks a Python (`SYNTHAX_PYTHON`, `.mamba\envs\synthax`, the conda
environment above, then `python` on PATH), checks that it imports numpy, pybullet and gymnasium, sets `PYTHONPATH=src`
(no `pip install -e` needed) and runs `python -m synthax.app`; arguments pass through. If the check fails it offers
(asks first) to build `.mamba\envs\synthax` with micromamba from `.tools\Library\bin` or PATH (about 265 MB from
conda-forge, git-ignored); it never installs without a yes. `tests/test_run_bat.py` starts it with `--no-window`.

**Drone (04)**

```bash
$PY scripts/drone_check.py                    # autopilot flight through the API on a free port
$PY scripts/evaluate_drone.py                 # autopilot and random, seeds 60000 to 60099, all three scenes
$PY scripts/evaluate_drone.py --episodes 20 --scenes tunnel --out runs/drone_eval.json
```

Results (2026-12-06, `scripts/evaluate_drone.py`, seeds 60000 to 60099, 100 per scene, Wilson 95%): the autopilot
succeeds 100/100 on `field_easy`, `field_dense` and `tunnel` (success [96%, 100%], no collision, no timeout; mean
465, 488 and 599 steps; closest approach of the drone's centre to a box 0.30, 0.29 and 0.22 m, the drone's half
diagonal being 0.17 m). Random crashes 100/100 in each (mean about 50 steps). The whole run takes about 4 minutes.

**Drone learner (12, 13)**: train it from the app (Drone bot, **Train a drone**). The commands below are the
advanced option; they, the times and what counts as good enough are in `docs/DRONE_TRAINING.md`.

```bash
$PY scripts/benchmark_drone.py                # env steps/s: 1 env, then 4, 5 and 6 SubprocVecEnv workers
$PY scripts/train_drone.py --out runs/drone_s0 --total-timesteps 15000000 --max-hours 1 --seed 0
$PY scripts/train_drone.py --out runs/drone_s0 --resume --total-timesteps 15000000 --max-hours 3
$PY scripts/evaluate_drone.py --model models/drone_s0.npz --out runs/drone_s0_eval.json
```

Benchmark (2026-12-15, random actions on `field_easy`, resets included): 1 env 1,265 env steps/s; SubprocVecEnv
1 worker 939, 4 workers 1,918, 5 workers 1,943, 6 workers 1,958, so training uses 4. The 3-minute smoke run trained
at about 1,550 steps/s with PPO updates (4 workers).

**Phase 5**
```bash
# Stage T (skips finished runs, resumes interrupted ones; about 50 min per run)
$PY scripts/run_phase5_training.py > runs/phase5_training.log 2>&1
# Stage E, once per model: model_a_v4, model_a_s1..s4, model_b_s0..s4 (about 7 min each)
$PY scripts/evaluate_worlds.py --model runs/<name>/best_model.zip \
    --vecnormalize runs/<name>/best_vecnormalize.pkl --workers 6
$PY scripts/phase5_report.py
```

Then write the conclusion under `## Conclusion` in `docs/report.md` (kept on regeneration), log the runs in
`docs/training_log.md` and update ROADMAP and PROGRESS. Phase 5 configuration: 5,000,000 steps, 8 envs,
`--vec-normalize --lr-schedule linear --eval-episodes 100 --eval-freq 250000`, `--randomization on` for Model B. Model A
seed 0 is `model_a_v4`.

**Stage 7C** (after Stage E, idle CPU)

```bash
$PY scripts/train_junction.py --run-name car_a_v1 --total-timesteps 2000000 --seed 0 --randomization off --traffic-levels 0,1,2
$PY scripts/evaluate_junction.py --model runs/car_a_v1/best_model.zip --vecnormalize runs/car_a_v1/best_vecnormalize.pkl --workers 2
$PY scripts/evaluate_junction.py --model oracle --workers 2
```

**Goal-only learner (03a)**

```bash
# a custom map document (the editor's Save; this one is the Narrow gap example saved to custom_maps/)
$PY scripts/train_goal.py --map custom_maps/narrow-gap-714a20d3.json --out runs/goal_gap_s0 --total-timesteps 3000000 --n-envs 4 --seed 0
$PY scripts/train_goal.py --junction --out runs/goal_junction_s0 --total-timesteps 5000000 --n-envs 4 --seed 0
# stop cleanly: create runs/<run>/STOP; continue: --out runs/<run> --resume --total-timesteps N
$PY scripts/evaluate_goal.py --map custom_maps/narrow-gap-714a20d3.json --model models/goal_gap_s0.npz --episodes 200 --start-seed 60000
$PY scripts/evaluate_goal.py --junction --model models/goal_junction_s0.npz --episodes 200 --start-seed 60000
```

**Training from the app (03b)**: draw or open a map on `#/custom` and press Train a bot (or Train a bot for this
junction in the Car console), pick Quick try (800,000 steps, about 10 min), Proper (3,500,000, about 40 min) or Long
(15,000,000, a few hours); the estimates assume about 1,440 steps/s. The app saves the map, starts
`train_goal.py --out runs/app-...` and opens `#/train`. Watch it now follows the run in the live view (driver
`model:run:<run>`: each new attempt loads the run's newest `latest.npz`, and Keep trying starts the next one); Learning
journey replays the milestones on seed 50000 and grades the final one on 50 tries against random, do-nothing and the
expert. A finished run exports `models/<run>.npz`, which the Bots panel offers to blank junction bots.
`& $PY scripts/train_check.py` checks the whole flow with a fake trainer in about 5 s.

Smoke runs (2026-12-05, 100,000 steps, 4 envs, seed 0, nothing else running): Narrow gap about 1,440 steps/s, the
curriculum went a -> b -> c1 -> c2 (promotions at episodes 119, 219, 319; rolling stage success 0.12 to 0.63 in a,
0.87 in b, about 0.68 in c2). Junction about 1,575 steps/s, stayed in stage a (rolling success 0 to 0.35, collisions
0.69 to 0.23). Evaluated on 50 seeds (50000 to 50049): Narrow gap full map with jitter, model 8% (4/50), random and
zero 0%, path follower 72%; junction levels 0 to 3, model 30%, random and zero 0%, oracle 98%. Duration estimates
(not measured): 3,000,000 steps on Narrow gap about 35 min; 5,000,000 on the junction about 1 to 2.5 hours, since
traffic levels 2 and 3 step about 2 to 3 times slower than level 0.

## Known issues and gotchas
**Slow things**
- `tests/test_training.py` takes about 96 s.
- Junction episodes are slow: about 1,640 control steps/s at level 0, 590 at level 3 (oracle, one process). Cars run
  Python every physics step. Check behaviour-preserving changes with `scripts/junction_fingerprint.py` before and after.

**Traps** (found by reading the code; not all reproduced by running)

- Extra junction bots take the bot arms' free start slots (9 in all); a level 3 junction can leave only 3, so a
  4th bot is refused (400), also on a `traffic_level` command, which then changes nothing.
- A `model:` bot uses the ego's observation layout from its own seat without sensor noise; models trained on noisy
  sensors may drive it a little differently.
- Custom maps share one observation shape (`CarSceneEnv`, 23 values), so the editor lists models after the first
  Test it, from the models that fit that map.
- Goal-only models take 24 (36 with tracks) values, so the editor and the junction console list them as
  incompatible; there is no live view of them yet. Their map hash, seed and steps are in `models/<run>.json`, not
  in the `.npz` manifest (its keys are fixed).
- `CustomSource` re-checks every jittered or staged scene (A*): about 30 ms per reset on Narrow gap, 0.5 s on a
  30 m map.
- `train_goal.py` counts an episode toward promotion only when it was played at the current stage; episodes already
  running at a promotion finish at the old stage. Its "best" model is the furthest stage, then the highest rolling
  stage success of the (stochastic) training episodes, not a separate validation.
- A car in plain `SceneEnv` is mis-driven: (speed, yaw rate) is read as (steer, throttle).
- The ego car in car envs weighs the domain-parameter mass (nominal 1.0 kg), not the car's 1.2 kg.
- `CarSceneEnv` observations scale speed by 1.0 m/s, although the car reaches 1.5 m/s (`JunctionEnv` uses 1.5).
- `JunctionEnv` does not penalise running the stop line or leaving the lane.
- `JunctionEnv` with a plain `EnvConfig` times out at 30 s; build configs with `junction_config()`.
- `min_clearance` and `actor_collisions` are sampled once per control step. `TraceSummary.min_clearance` is centre to
  centre, unlike `info["min_clearance"]`.
- `train.py --resume` ignores other flags, but the default `--total-timesteps` (2,000,000) overrides the saved budget:
  always pass it. Resume with a linear schedule is untested.
- Adjacent training seeds share 7 of 8 environment seeds (env i gets `seed + i`).
- Randomly drawn training level seeds can fall into reserved ranges (rare).
- Report scripts overwrite committed files by default: `solvability_report.py` (pass `--out`; `evaluate_policy.py` reads
  `docs/solvability.md`), `run_junction_oracle.py`, `find_demo_seeds.py` (the playlist).
- Client: after a `seed` or `traffic_level` command the scene and overlays stay stale until "Load scene". Keep trying
  starts each attempt with that `seed` command, so it inherits this.
- App: settings live in `localStorage`, which is per address; with the default free port they reset on each start.
- App: `app_check.py` ends the app with `terminate()`, so that run skips the clean shutdown (closing the window does
  not).
- Client: a situation card loads the junction with the seed in Advanced; the console's model picker lists models
  that fit the junction only.
- Server: `train/stop` and `eval/cancel` check no content type or origin;
  a driver failure during reset leaves the session half reset; `play` advances nothing without an open stream.
- `export-html` without `--scene` rebuilds junction traces as left-hand traffic.
- `.npz` files whose stem has dots, spaces or over 64 characters are silently not listed.
- `pyproject.toml` declares no package data: use the editable install.

- Flaky under load (seen once, 2026-12-15, during a full `pytest -q`): `test_server_custom.py::
  test_oversize_content_type_method_and_route` got `ConnectionAbortedError` (WinError 10053) reading the answer to an
  oversized body; it passes alone. Probably the server answering and closing before the client has sent the whole
  body (not investigated). The same pattern (a 403 sent before a POST body is read) once aborted
  `test_server_train_drone.py::test_off_by_default` (2026-12-16); that test now posts no body.

**Evaluation caveats**
- HRP is mild for the trained policies: in Stage E both groups score slightly higher in HRP than in D (the
  `model_a_v4` dry run gave D 79.5%, HRP 78.7%). Strengths are pre-registered; any change must be recorded and stated
  in the report.
- Model A seed 0 was the tuned configuration, which favours Model A slightly.

**Environment**
- Golden hashes are platform-bound and skip elsewhere. Git warns LF to CRLF on commit (harmless).
- CI (`.github/workflows/ci.yml`) has not been verified on GitHub.

**Older docs that lag the code** (this file and the code win)

- `ROADMAP.md` contains superseded status text.
- `scene_format.md` and `scene_platform.md` still say `car` is not simulated.
- `seeds.md` says the parameter stream is `spawn(1)[0]` and omits the hidden-effects child.
- `README.md` does not cover the server, client or models.

## Decisions log
- Differential-drive robot first; the drone comes later, in minimal form.
- Frictionless ground; tyre forces applied by code so mass and friction matter.
- Model A accepted at 80.8%; Model B gets the same 5,000,000-step budget.
- Phase 5: 5 training seeds per model, primary metric success in HRP, exact one-sided permutation test, definitions and
  HRP strengths fixed before evaluation (`docs/evaluation.md`).
- New scene code sits beside the frozen engine and copies from it rather than changing it.
- Torch stays out of the library; the model runtime is numpy only.
- Junction sidewalk of 0.25 m kept; traffic keeps left by default; bots never yield to the ego.
- Pedestrians deferred.
- Canvas 2D only, because the laptop GPU is weak.
- Server is local only; training from the API is opt-in.
- The app is the live page in a native window (pywebview optional, never a dependency); one dark theme.
- The demo view draws into a fixed 16:9 backing store (1080p, 720p when slow) scaled to the window, so the picture
  looks the same at every window size.
- Goal-only learner: no route, path errors or speed input in the observation; new files beside the existing envs, so
  every recorded hash and the junction digest stay the same.
- Drone learner (12): the same PPO and curriculum pattern as the car, the reward unchanged (the smoke run left its
  hover phase by itself, so no flag was added); stages come from the shipped generators so d3, e and f are the
  shipped scenes; a model is offered on the Drone screen only by its sidecar; the training screen stays car only.
- Drone training in the app (13): progress lives on the Drone screen, not on `#/train`, and uses its own routes, so
  the car's training screen, status and progress are unchanged; Keep trying is on for every drone pilot.
- Watching (13 watch it learn): the viewer flies the learner as it practises, noise included, because that is what
  the learner does and what its success figure counts; the world changes only between attempts. Sitting is not cut
  short or hidden.
- Drone (04): a scripted autopilot only, no drone learning; drone code in its own package; physics thrust plus body rates
  with an inner rate loop rather than four motor forces.
- Keep trying is a client loop over the existing `seed` and `play` commands, not a server feature; following a run
  reloads its `latest.npz` at each reset rather than watching the file. The map check marks and warns, it never blocks.

---

Last updated: 2026-12-17, after removing the stale handoff docs and the unused `.venv/` and adding `run.bat` (tag v1.0.5-submission).
