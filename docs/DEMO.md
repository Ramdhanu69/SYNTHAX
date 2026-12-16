# Demo script (10 minutes)

Run from the repository root. Numbers are from `docs/report.md`, `docs/CONTEXT.md` and `runs/goal_eval/`; say their
limits out loud.

## Before the demo
- [ ] Laptop plugged in, power mode on performance, notifications off, nothing else running (training, browsers).
- [ ] `models/` holds `goal_gap_s0.npz` and `goal_junction_s0.npz` (with their `.json`). The Narrow gap map is an
  example built into the editor, so `custom_maps/` may be empty. Optional: a drone model (for example `drone_s0.npz`
  with its `.json`, or one trained from the Drone screen's **Train a drone**) for row 6b.
- [ ] Start the app from the desktop shortcut (`python -m synthax.app` from the repository root). The home screen shows
  Car bot, Drone bot and Custom.
- [ ] Run `python scripts/final_check.py` once the day before; it must print all PASS.
- [ ] Open `docs/report.md` in a tab for the experiment slide.
- [ ] Fallback for the whole demo: `python -m synthax.app --no-window` and open the printed address in a browser.

## Steps

| # | Min | Screen and clicks | Say (one sentence) | Fallback if it fails |
| --- | --- | --- | --- | --- |
| 1 | 0-2 | `docs/report.md`, the Primary result and the extrapolation table. | "We tested whether randomizing the world in training makes a driving bot more robust, and it did not: in the held-out HRP world Model A got 77.0% and Model B 67.9% (p = 0.9524, Cliff's delta -0.60), so criterion 3 is not met." Add: "Model B degraded less as settings got harder, and the two were equal at the extreme (65.3% against 65.7%); 5 seeds each, nothing tuned after seeing results." | Quote the same numbers from the README's headline section. |
| 2 | 2-4 | Home, **Car bot**. The screen opens on seed 0, so open **Advanced**, type 40000 in **Seed**, then press **Quiet road** (traffic level 1) and **Expert driver**, then **Play** (or **Start demo mode** under Advanced for the playlist: clean seeds 40000 to 40002). Switch the camera (Chase, then Bird's-eye). | "A scripted driver crosses a junction with traffic; the scene is plain data and the physics is a 2D car model." | Press Restart and Play again; if the picture is blank, set Picture to the top-down map under Advanced. |
| 3 | 4-5 | Same screen, type 40055 in **Seed** and press **Quiet road**, **Play** (the long wait); then 40048, **Quiet road**, **Play** (a close call, 0.30 m). | "Sometimes the car waits 7.5 s for a gap, and sometimes the margin is small." | Use Start demo mode, which plays the playlist on its own. |
| 4 | 5-7 | Home, **Custom**, open the **Narrow gap** example, **Test it** with the path follower (it opens the Car screen and plays), then **Back to the map editor**, pick Driver `Model: goal_gap_s0 (tanh 64-64-2) · trained on this map` (models trained on this map are listed first) and **Test it** again; **Keep trying** is on for a model, so it carries on with new seeds until you press Space. The route is hidden unless the Route tool is chosen; the trained bot is never told it. | "On this one map the learner, which sees no route, reached the goal in 200 of 200 held-out seeds (Wilson 0.98 to 1.00) against 77.5% for the scripted path follower; it is trained on this one map with small jitter, one training seed, so it is not a general driver." | Quote the numbers from `runs/goal_eval/goal_gap_s0_narrow-gap-714a20d3.json`; show the path follower only. |
| 5 | 7-8 | Back to **Car bot**; say, do not run: junction learner. The **Learning journey** opens only from the Training screen of a run started in this app session (a Quick try takes about 10 minutes); in a fresh session it says "No training run yet.", so skip it. While a run is training, **Watch it now** on its Training screen follows it in the live view: each new attempt loads the run's newest model, and **Keep trying** (on for a trained bot) starts the next attempt by itself and shows the attempt number and a tally of arrived, crashed and timed out; Space stops it. | "On the junction with traffic the learner reaches the goal 52.5% of the time (0.46 to 0.59), with 6.5% collisions and 41% timeouts, against 100% for the oracle, so it is partly learned." | Skip the journey; say the numbers. |
| 6 | 8-9 | Home, **Drone bot**. **Keep trying** is on for every pilot here; untick it so the seed stays put. The screen opens on seed 0, so open **Advanced**, type 60019 in **Seed** and press **Fly this seed**. **Obstacle field, easy**, pilot Autopilot, **Play**. Then **Tunnel**, **Play** (the seed stays). Then **Obstacle field, dense**, **Play**. Then pilot Random, **Restart**, **Play**. | "The scripted autopilot reaches the goal 100 of 100 on each of three scenes (seeds 60000 to 60099) and random commands crash 100 of 100." | If a flight stalls, press Restart; else show the readout and quote the numbers. |
| 6b | 9-9.5 | **Optional: only if `models/` holds a drone model** (for example `drone_s0.npz` with its `.json`, or one trained with **Train a drone** on this screen); otherwise skip this row. Same screen, **Obstacle field, easy**, pilot `A trained model: drone drone_s0 (reached phase ...)`, **Play**; choosing a pilot ticks **Keep trying** again, so it flies seed after seed with a tally until you press Space. | Say the phase it reached and its numbers from `runs/drone_s0_eval.json`: "This drone learned to fly by trial, in phases from an empty arena up; it reached phase ... and succeeds ...% on the held-out easy field, against 100% for the autopilot." | Skip it and say the drone learner's training plan exists but is not the result. |
| 7 | 9.5-10 | Say the limits: one-map learner, single seed, mild HRP, scripted drone autopilot (a drone learner only if row 6b ran, one seed), 2D car physics. | "These are the limits; the engine is the product and everything is reproducible from the seeds." | None needed. |

**Drone seed.** Seed 60019 was chosen because the autopilot keeps at least 0.2 m between the drone's body and every
box in all three scenes: measured over seeds 60000 to 60099 (2026-12-09) as the closest approach of the drone's centre
to a box minus its 0.17 m half diagonal, the body clearance on seed 60019 is 0.49 m (`field_easy`), 0.49 m
(`field_dense`) and 0.21 m (`tunnel`). Seed 60090 also qualifies in all three. Many tunnel seeds pass much closer
(the smallest is 0.05 m), which looks like a near miss on screen; seed 60000 gives 0.19, 0.25 and 0.18 m.

## Faculty demo: watch the drone learn (about 3 minutes)

Start the app, open **Drone bot**, close other programs. The drone in the 3D view is a saved copy of the learner,
flown for you to watch; the real training attempts run in the background and the big counter is theirs. Times are
from one laptop and vary; a new phase takes about 3 to 5 minutes, so press Start a few minutes before you begin if
you want the unlock inside the talk.

| Min | Do | On screen | Say |
| --- | --- | --- | --- |
| 0:00 | **Train a drone**, **Quick try**, start. | "Learning from nothing: waiting for its first checkpoint" for about half a minute, then "Watching the learner". | "Nothing about flying is programmed: it reads numbers from its sensors and sets the motors." |
| 0:30 | Nothing; it retries by itself. | It flails, drops and hits the wall; red trails with crosses. | "Each crash is feedback. The counter is how many attempts it has really made." |
| 1:00 | Speed: **Super fast**. | It mostly stays on the floor; grey trails. | "First it learns that staying down cannot crash. That is real; it gets past it by itself." |
| 2:30 on | Nothing. | The banner "Phase b unlocked" and, at the next attempt, a far goal. | "It reached the near goal often enough, so the world gets harder." |
| then | Speed: **Normal**. Under **Watch**: **Untrained**, then **Newest**. | The untrained drone flails and crashes; after the unlock, the newest one flies. | "The same drone before and after a few minutes of practice. It still fails often: this is a short run, not a finished pilot." |

- No unlock yet: keep talking over the trails; **Newest** may still mostly stay on the floor.
- Do not press **Stop** early in the talk: a run stopped in its first minutes leaves a model that cannot take off.
- To show a clean flight whatever training does: pick **Autopilot** under Pilot, and say it is scripted, not learned.
- The **Watch** row is there only for a run started in this session of the app.

## If something fails live
1. Restart the app from the shortcut; settings reset on each start and that is fine.
2. Window does not open: `python -m synthax.app --no-window`, open the printed address in Edge or Chrome.
3. A model is missing from the list: check `models/`, then press Play with the oracle or path follower instead.
4. Anything slow: close other programs; the picture quality setting can be set to Fast in the settings dialog.
5. Last resort: read the numbers from this page and `docs/report.md`.
