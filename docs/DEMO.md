# Demo script (10 minutes)

Run from the repository root. Numbers are from `docs/report.md`, `docs/CONTEXT.md` and `runs/goal_eval/`; say their
limits out loud.

## Before the demo
- [ ] Laptop plugged in, power mode on performance, notifications off, nothing else running (training, browsers).
- [ ] `models/` holds `goal_gap_s0.npz` and `goal_junction_s0.npz` (with their `.json`), and `custom_maps/` holds the
  Narrow gap map (`narrow-gap-714a20d3.json`).
- [ ] Start the app from the desktop shortcut (`python -m synthax.app` from the repository root). The home screen shows
  Car bot, Drone bot and Custom.
- [ ] Run `python scripts/final_check.py` once the day before; it must print all PASS.
- [ ] Open `docs/report.md` in a tab for the experiment slide.
- [ ] Fallback for the whole demo: `python -m synthax.app --no-window` and open the printed address in a browser.

## Steps

| # | Min | Screen and clicks | Say (one sentence) | Fallback if it fails |
| --- | --- | --- | --- | --- |
| 1 | 0-2 | `docs/report.md`, the Primary result and the extrapolation table. | "We tested whether randomizing the world in training makes a driving bot more robust, and it did not: in the held-out HRP world Model A got 77.0% and Model B 67.9% (p = 0.9524, Cliff's delta -0.60), so criterion 3 is not met." Add: "Model B degraded less as settings got harder, and the two were equal at the extreme (65.3% against 65.7%); 5 seeds each, nothing tuned after seeing results." | Quote the same numbers from the README's headline section. |
| 2 | 2-4 | Home, **Car bot**. Press **Play** with the oracle driver on the default junction (seed 40000, level 1; or Start demo mode for the playlist: clean seeds 40000 to 40002). Switch the camera (chase, then bird's-eye). | "A scripted driver crosses a junction with traffic; the scene is plain data and the physics is a 2D car model." | Press Reset and Play again; if the picture is blank, set Picture to the top-down view. |
| 3 | 4-5 | Same screen, load the long wait (seed 40055, level 1) and a close call (seed 40048, level 1). | "Sometimes the car waits 7.5 s for a gap, and sometimes the margin is small." | Use Start demo mode, which plays the playlist on its own. |
| 4 | 5-7 | Home, **Custom**, open the **Narrow gap** example, **Test it** with the path follower, then with `goal_gap_s0`. | "On this one map the learner, which sees no route, reached the goal in 200 of 200 held-out seeds (Wilson 0.98 to 1.00) against 77.5% for the scripted path follower; it is trained on this one map with small jitter, one training seed, so it is not a general driver." | Quote the numbers from `runs/goal_eval/goal_gap_s0_narrow-gap-714a20d3.json`; show the path follower only. |
| 5 | 7-8 | Back to **Car bot**; say, do not run: junction learner. Or open **Learning journey** if a finished run is listed. | "On the junction with traffic the learner reaches the goal 52.5% of the time (0.46 to 0.59), with 6.5% collisions and 41% timeouts, against 100% for the oracle, so it is partly learned." | Skip the journey; say the numbers. |
| 6 | 8-9.5 | Home, **Drone bot**. Scene `field_easy`, pilot autopilot, seed 60000, **Play**. Then scene `tunnel`, seed 60000. Then `field_dense`. Then pilot random. | "The scripted autopilot reaches the goal 100 of 100 on each of three scenes (seeds 60000 to 60099) and random commands crash 100 of 100; there is no drone learning." | If a flight stalls, press Restart; else show the readout and quote the numbers. |
| 7 | 9.5-10 | Say the limits: one-map learner, single seed, mild HRP, scripted drone, 2D car physics. | "These are the limits; the engine is the product and everything is reproducible from the seeds." | None needed. |

## If something fails live
1. Restart the app from the shortcut; settings reset on each start and that is fine.
2. Window does not open: `python -m synthax.app --no-window`, open the printed address in Edge or Chrome.
3. A model is missing from the list: check `models/`, then press Play with the oracle or path follower instead.
4. Anything slow: close other programs; the picture quality setting can be set to Fast in the settings dialog.
5. Last resort: read the numbers from this page and `docs/report.md`.
