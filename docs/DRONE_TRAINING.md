# Teaching the drone to fly: the training plan

The drone learner starts knowing nothing. It sees only what `DroneEnv` gives it (20 range rays, the goal's
direction and distance, its velocity, roll and pitch, its previous action), never the autopilot's path. It is
trained with PPO in phases (the drone curriculum in `src/synthax/train/curriculum.py`); it moves to the next
phase when 70 of its last 100 episodes in the current one reach the goal, and never goes back.

| Stage | What the drone faces |
|---|---|
| a | empty arena, goal about 2 m away |
| b | empty arena, goal at full distance (14 m across the 16 m field) |
| c | empty arena, goal at random heights and sideways positions |
| d1 | a third of the `field_easy` boxes |
| d2 | two thirds of the `field_easy` boxes |
| d3 | the full `field_easy` layout |
| e | `field_dense` |
| f | the tunnel |

A learned drone may not reach the later phases. Passing a to c alone is already a real result: a drone that
flies from point to point in open space by itself. ("Phase" in the app and "stage" in the files mean the same.)

## Train it from the app (the usual way)

1. Start the app (`python -m synthax.app`, or the desktop shortcut) and open **Drone bot**.
2. Press **Train a drone** (below the status line), pick how long, and press **Start training**:
   - **Quick try**, about 10 minutes (900,000 steps);
   - **Proper**, about 1 hour (5,500,000 steps);
   - **Long**, a few hours (15,000,000 steps, about 2 h 40 min at the measured speed).

   The times are estimates from the measured speed below; phases with obstacles may run a little slower.
3. While it trains, the Drone screen shows the phase ladder (a, b, c, d1, d2, d3, e, f, the current one marked),
   the success rate in the current phase, the number of attempts and the time left (an estimate), and the 3D view
   watches the learner: a saved copy of it flies attempt after attempt. Pick another pilot under **Who flies?** to
   fly something else meanwhile.
4. **Stop and keep what it learned** ends it cleanly at any time: it saves and exports the best model first.
5. When it ends, the screen says what was reached ("Finished. Reached phase d1.") and the new model appears under
   **Who flies?** with its phase. No restart is needed. A partial result is a valid result; a run stopped in its
   first minutes gives a model that cannot take off yet.

Only one training run (car or drone) runs at a time. The run's files are in `runs/app-drone-<date>-<time>/` and
the model is `models/app-drone-<date>-<time>.npz` with its `.json`. To continue an app run for longer, or to train
the tunnel separately, use the commands below.

## Advanced: the commands

The rest of this page is the command-line way: the same script, with resume, `--max-hours` and the separate
tunnel run.

### Before you start

- Plug in the laptop and close other heavy apps (browsers with many tabs, games, video calls). Training uses
  5 processes (4 environment workers and the learner).
- Open PowerShell in the repository folder and set the Python path once per window:

```powershell
$PY = "C:\Users\mukhe\AppData\Roaming\mamba\envs\.conda\python.exe"
```

### Speed on this laptop (measured 2026-12-15)

`scripts/benchmark_drone.py` (random actions on `field_easy`, resets included):

| Setup | Environment steps per second |
|---|---|
| 1 environment in one process | 1,265 |
| 1 SubprocVecEnv worker | 939 |
| 4 workers | 1,918 |
| 5 workers | 1,943 |
| 6 workers | 1,958 |

Beyond 4 workers there is almost no gain, so the training script uses 4 (`--n-envs 4`). With the PPO updates
included, the 3-minute smoke run trained at about 1,550 steps per second (278,528 steps in 180 s). The times
below assume that speed. Stages with obstacles may run a little slower (not measured).

### The commands, in order

#### 1. Phases a to c (about 1 hour)

```powershell
& $PY scripts/train_drone.py --out runs/drone_s0 --total-timesteps 15000000 --max-hours 1 --seed 0
```

- `--total-timesteps 15000000` is the budget for steps 1 and 2 together, so the learning rate falls once over
  the whole plan. `--max-hours 1` ends this part cleanly after an hour (about 5.5 million steps).
- The smoke run passed a, b and c within 280,000 steps, so an hour leaves plenty of room. If the drone
  passes c sooner, the run simply goes on into d1 and d2.
- Expected wall time: 1 hour.

#### 2. Continue into d1 to e (up to 3 more hours)

```powershell
& $PY scripts/train_drone.py --out runs/drone_s0 --resume --total-timesteps 15000000 --max-hours 3
```

- Continues from the newest checkpoint of step 1 with the same curriculum state. It ends at 15,000,000 steps
  (about 1.7 hours after an hour-long step 1) or after 3 hours, whichever comes first.
- If it is still in d2 or d3 at the end and you want more, resume again with a higher budget, for example
  `--total-timesteps 25000000 --max-hours 2`. The learning rate then rises again for the extra steps (a
  restart of the linear schedule); that is expected.

#### 3. The tunnel (optional, a separate run, about 1 hour)

```powershell
& $PY scripts/train_drone.py --out runs/drone_tunnel --start-stage f --init-from runs/drone_s0/best_model.zip --total-timesteps 5000000 --max-hours 1.5 --seed 0
```

- Starts a new run at stage f with the weights of the best model of `runs/drone_s0`, so the drone does not
  learn to fly again from nothing. 5,000,000 steps take about 55 minutes.

#### 4. Evaluate (about 10 minutes)

```powershell
& $PY scripts/evaluate_drone.py --model models/drone_s0.npz --out runs/drone_s0_eval.json
& $PY scripts/evaluate_drone.py --model models/drone_tunnel.npz --scenes tunnel --stages --out runs/drone_tunnel_eval.json
```

Held-out seeds 60000 to 60099 on `field_easy`, `field_dense` and `tunnel`, the learner beside the autopilot
and random, with Wilson 95% intervals; and the learner alone on stages b (empty arena), d1 (a third) and d2
(two thirds) on the same seeds. The seeds are fixed in advance; do not change them after seeing results.

### Watching and stopping

- Progress, one line every 4,096 steps (stage, rolling stage success, success, crash and timeout rates of the
  last 100 episodes, mean return):

```powershell
Get-Content runs\drone_s0\progress.jsonl -Tail 3 -Wait
```

- Promotions are printed in the window and in `runs\drone_s0\train.log` ("curriculum: stage d1 from step ...").
- To stop cleanly at any time (it saves, checkpoints and exports the best model first):

```powershell
New-Item runs\drone_s0\STOP
```

- Closing the window instead loses everything since the last checkpoint (every 250,000 steps, about 3
  minutes); `--resume` continues from that checkpoint.
- When a run ends it writes `models/drone_s0.npz` and `models/drone_s0.json`. The app's Drone screen then
  offers it under Who flies? as "A trained model: drone drone_s0 (reached phase ...)" (reopen the Drone
  screen to refresh the list). The car's training screen (`#/train`) does not follow the drone; drone runs started
  in the app show their progress on the Drone screen.

## What counts as good enough to show

- **Reached phase d1** (passed c): flies from point to point in open space, at any height. A real result.
- **Reached phase e** (passed d3): flies the `field_easy` layout on its own at 70% rolling success.
- **Passed e or the tunnel**: a strong result. The autopilot succeeds 100/100 in every scene for comparison.

The sidecar (`models/<run>.json`) records the stage of the best model (`stage`), its rolling success there
(`stage_success`), the seed and the steps. "Reached phase X" means it passed the phase before X.

## What the smoke run showed (2026-12-15, 3 minutes, 4 workers, seed 0)

| Steps | Stage | Success | Crash | Timeout | Mean return |
|---|---|---|---|---|---|
| 4,096 | a | 1% | 99% | 0% | -11.3 |
| 53,248 | a | 1% | 21% | 78% | -5.2 |
| 102,400 | a | 0% | 8% | 92% | -3.8 |
| 151,552 | a | 8% | 14% | 78% | -3.4 |
| 200,704 | a | 56% | 44% | 0% | 1.3 |
| 249,856 | b | 67% | 33% | 0% | 14.4 |
| 278,528 | d1 | 64% | 36% | 0% | 13.7 |

Rates over the last 100 training episodes. Promotions: b at step 207,900, c at 253,516, d1 at 272,908.

- **Hover trap, seen and left by itself.** From about 50,000 to 150,000 steps the drone learned to stay up and
  not crash: up to 92% of episodes timed out, with few crashes and no successes, and returns near -4 (the time
  penalty). It moved on by itself by 200,000 steps. The reward was not changed and no flag was added. If a
  longer run sits in this pattern for more than about a million steps, that is the trap.
- **Crashes at take-off** dominate the first few thousand steps (99% crashes), as for any random flyer.
- A quick look at that 3-minute model on 10 held-out seeds (60000 to 60009; too few for a result): 4 of 10 on
  `field_easy`, 10 of 10 in the empty arena (b and c), 5 of 10 on stage a (the close goal it had passed; the
  failures there were crashes, not looked into further), 7 of 10 on d1, 5 of 10 on d2.

These numbers come from one short run of one seed. A longer run may go differently.

An app smoke run (2026-12-16, started through the server's drone route with the real script, stopped after
108 s): 133,376 steps, still in phase a (the hover phase), stopped by its STOP file, saved and exported, and then
listed under Who flies? at once.
