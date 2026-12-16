// The Drone screen's console in plain words: scene cards, who flies, speeds, the session request,
// the seed box, the status line, the HUD readout and "Train a drone" (how long, the request, the
// training block's words). Pure; droneview.js does the DOM.

import { formatDuration, pctText } from "./training.js";

export const DRONE_SCENES = [
  { id: "field_easy", title: "Obstacle field, easy", text: "A few pillars and walls between the start and the goal." },
  { id: "field_dense", title: "Obstacle field, dense", text: "Many pillars and walls; the way through is narrow." },
  { id: "tunnel", title: "Tunnel", text: "A bending tunnel with rings and blocks to slip through." },
];

export const SPEEDS = [1, 4, 20]; // playback asked of the server: Normal, Fast, Super fast (the server's most)
export const MAX_SEED = 2 ** 31 - 1;

export function speedLabel(v) {
  return ["Normal", "Fast", "Super fast"][SPEEDS.indexOf(v)];
}

export const RATE_WINDOW = 2; // s of flying the measured rate covers
export const newRate = () => ({ speed: null, last: null, spans: [] });

// The rate really achieved: sim seconds against wall seconds between consecutive frames of one
// flight. The pause between attempts is not flying, so it is not counted.
export function rateStep(rate, frame, now) {
  const same = frame.speed === rate.speed;
  let spans = same ? rate.spans : [];
  if (same && rate.last && frame.time > rate.last.time) spans = [...spans, [frame.time - rate.last.time, (now - rate.last.now) / 1000]];
  let wall = spans.reduce((sum, [, w]) => sum + w, 0);
  while (spans.length > 1 && wall > RATE_WINDOW) {
    wall -= spans[0][1];
    spans = spans.slice(1);
  }
  return { speed: frame.speed, last: frame.running && !frame.done ? { time: frame.time, now } : null, spans };
}

export function rateText(rate) {
  const [sim, wall] = rate.spans.reduce(([s, w], span) => [s + span[0], w + span[1]], [0, 0]);
  const name = speedLabel(rate.speed) || "Normal";
  if (wall < 0.25) return name;
  const x = sim / wall;
  return `${name} (running at ${x < 10 ? Math.round(x * 10) / 10 : Math.round(x)}x)`;
}

export const DRONE_ENV_ID = "Synthax-Drone-v0";

// A trained drone model: it fits the drone, and its sidecar record (models/<run>.json, written by
// scripts/train_drone.py) says it was trained as a drone with this observation size.
export function isDroneModel(m) {
  const r = m.record;
  return Boolean(m.compatible && m.kind !== "builtin" && r && r.env_id === DRONE_ENV_ID && m.manifest && r.obs_dim === m.manifest.obs_dim);
}

// Watching a training run: the pilot is the run's newest model, or one of its milestones ("run:<run>/NN_label").
export const watchDriver = (run, model = null) => `model:${model || `run:${run}`}`;

// "Who flies?" options from GET /api/models?scene=drone: the autopilot, every trained drone model
// (in the registry's order) with the curriculum stage it reached, else one disabled line saying
// none is trained yet, then random. "Reached phase X" means it passed the phase before X. While a
// run is watched (`watch`: { run, model, title }), the learner comes first.
export function driverOptions(models = [], watch = null) {
  const fit = models.filter(isDroneModel);
  const trained = fit.length
    ? fit.map((m) => ({
      value: `model:${m.id}`,
      label: `A trained model: ${m.name || m.id}${m.record.stage ? ` (reached phase ${m.record.stage})` : ""}`,
    }))
    : [{ value: "", label: "A trained model (no drone model trained yet)", disabled: true }];
  const learner = watch ? [{ value: watchDriver(watch.run, watch.model), label: `The learner: ${watch.title}` }] : [];
  return [...learner, { value: "autopilot", label: "Autopilot" }, ...trained, { value: "random", label: "Random" }];
}

// The seed box's number, or null when it is not a whole number from 0 to MAX_SEED.
export function parseSeed(text) {
  const s = String(text ?? "").trim();
  if (!/^\d+$/.test(s)) return null;
  const n = Number(s);
  return n <= MAX_SEED ? n : null;
}

export function sessionRequest(scene, seed, driver) {
  return { scene: "drone", params: { scene }, seed, driver };
}

const CAPITAL = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// One line for the status box: the driver's own words, or what the episode is doing. After an
// attempt ends it says what comes next; `retrying` is true while Keep trying starts the next one.
export function statusLine(frame, retrying = false) {
  if (!frame) return "Getting ready";
  if (frame.waiting) return frame.driver_status; // a watched run with no checkpoint yet: nothing flies
  if (!frame.running && !frame.done && frame.step === 0) return "Ready: press Play"; // before the pilot's own words
  if (frame.done) {
    const what = frame.driver_status ? CAPITAL(frame.driver_status) : "Finished";
    return `${what}. ${retrying ? "Trying again in a moment." : "Press Restart."}`;
  }
  if (frame.driver_status) return CAPITAL(frame.driver_status);
  if (!frame.running) return frame.step === 0 ? "Ready: press Play" : "Paused";
  return frame.driver === "random" ? "Flying at random" : "Flying";
}

// The HUD's readout: altitude and speed with units, and the time.
export function hudText(frame) {
  const h = frame.hud;
  return { altitude: `${h.altitude.toFixed(1)} m`, speed: `${h.speed.toFixed(1)} m/s`, time: `${h.time.toFixed(1)} s` };
}

// "Train a drone": the measured training speed (docs/DRONE_TRAINING.md: about 1,550 steps a second
// with 4 workers, PPO updates included). The durations are estimates from it.
export const DRONE_TRAIN_SPEED = 1550;
export const DRONE_DURATIONS = [
  { id: "quick", title: "Quick try", text: "About 10 minutes", steps: 900_000 },
  { id: "proper", title: "Proper", text: "About 1 hour", steps: 5_500_000 },
  { id: "long", title: "Long", text: "A few hours", steps: 15_000_000 },
];

// The POST /api/train/drone/start body.
export function droneTrainRequest(durationId) {
  const d = DRONE_DURATIONS.find((x) => x.id === durationId) || DRONE_DURATIONS[0];
  return { total_timesteps: d.steps };
}

// The phase ladder from GET /api/train/drone/progress: each phase "done", "current" or "todo".
export function phaseLadder(p) {
  const at = p && p.phases ? p.phases.indexOf(p.stage) : -1;
  return ((p && p.phases) || []).map((name, i) => ({ name, state: i < at ? "done" : i === at ? "current" : "todo" }));
}

export const PHASE_TEXT = {
  a: "close goal, empty arena",
  b: "open space, far goal",
  c: "open space, the goal at any side and height",
  d1: "a third of the obstacles",
  d2: "two thirds of the obstacles",
  d3: "all the obstacles",
  e: "a dense obstacle field",
  f: "the tunnel",
};
export const BANNER_MS = 2000;

// The words over the 3D view while a run is watched: the ladder lights the phase of the world being
// flown (a milestone's own phase, else the run's), the run's true attempt count and this screen's.
export function watchView(p, frame, watch, attempt) {
  const stage = (watch.model ? frame && frame.stage : p.stage) || "a";
  return {
    stage,
    ladder: phaseLadder({ phases: p.phases, stage }),
    phase: `Phase ${stage}: ${PHASE_TEXT[stage] || "a training phase"}`,
    attempts: `Attempt ${Math.round(p.episodes || 0).toLocaleString("en-GB")}`,
    watching: `Watching attempt ${attempt}`,
    success: `Success in this phase ${pctText(p.stage_success)}`,
  };
}

// The Watch row: the run's saved milestones as they exist, then its newest model (which the final one is).
export function watchChoices(p) {
  if (!p.run) return [];
  const saved = (p.milestones || []).filter((m) => m.label !== "final")
    .map((m) => ({ model: m.model, title: m.label === "untrained" ? "Untrained" : `Phase ${m.label.replace("stage_", "")}` }));
  return [...saved, { model: null, title: "Newest" }];
}

// The banner's words when the run was promoted since the last look (`seen`: { run, number }), else "".
export function unlocked(seen, p) {
  return seen && seen.run === p.run && seen.number && p.stage_number > seen.number ? `Phase ${p.stage} unlocked` : "";
}

// The training block's words (GET /api/train/drone/progress); `show` is false before any run.
export function droneTrainView(p) {
  if (!p || !p.run) return { show: false };
  const has = Boolean(p.series && p.series.length);
  let line;
  if (p.running) {
    line = p.stopping ? "Stopping: saving what it has learned"
      : !has ? "Starting up: the first results come after a few thousand steps."
        : `Training: phase ${p.stage} (${p.stage_number} of ${p.stage_count})`;
  } else if (p.model) {
    line = p.reached ? `Finished. Reached phase ${p.reached}.` : "Finished.";
  } else {
    line = p.returncode ? `Training ended with an error (code ${p.returncode}); see train.log in runs/${p.run}.` : "Training ended without a model.";
  }
  return {
    show: true,
    running: Boolean(p.running),
    line,
    ladder: phaseLadder(p),
    success: has ? pctText(p.stage_success) : "-",
    attempts: has ? Math.round(p.episodes).toLocaleString("en-GB") : "-",
    eta: p.running && !p.stopping && p.eta_seconds !== null && p.eta_seconds !== undefined ? `about ${formatDuration(p.eta_seconds)}` : "-",
    canStop: Boolean(p.running && !p.stopping),
  };
}
