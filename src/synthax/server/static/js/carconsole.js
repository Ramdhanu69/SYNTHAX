// The simple console of Car mode: situations, who drives, speeds and the status line in
// plain words, and how each choice maps onto a session. Pure; shell.js does the DOM.

import { drivable, driverName, modelLabel, modelOfDriver } from "./models.js";
import { botColor } from "./theme.js";
import { formatSteps } from "./training.js";
import { outcomeOf } from "./keeptrying.js";

export const SITUATIONS = [
  { id: "quiet", title: "Quiet road", text: "A few other cars and plenty of room.", traffic: 1 },
  { id: "busy", title: "Busy junction", text: "Steady traffic crossing from every side.", traffic: 2 },
  { id: "rush", title: "Rush hour", text: "Dense traffic with short gaps.", traffic: 3 },
];

export const DRIVERS = [
  { id: "expert", title: "Expert driver", text: "Follows the rules and sees every car.", driver: "oracle" },
  { id: "model", title: "A trained model", text: "Drives from what its sensors pick up.", driver: null },
  { id: "random", title: "Random driver", text: "Steers and presses the pedals at random.", driver: "random" },
];

// Extra junction bots (Advanced, Bots): at most MAX_BOTS, each with one of these drivers or
// a trained model.
export const MAX_BOTS = 4;
export const BOT_DRIVERS = [
  { driver: "oracle", label: "Expert driver" },
  { driver: "path", label: "Path follower" },
  { driver: "blank", label: "Blank (waits for a learner)" },
];

export function botDriverOptions(models) {
  return [...BOT_DRIVERS, ...trainedModels(models).map((m) => ({ driver: m.driver, label: "Model: " + m.label }))];
}

// A blank bot's choices: stay blank (it does nothing), a trained bot from a goal training run
// (its .json record gives map name, steps and when; newest first), or train a new one.
export const BLANK = "blank";
export const NEW_BOT = "train";

export function trainedBots(models) {
  return drivable(models)
    .filter((m) => m.kind === "npz" && m.record && m.manifest && m.manifest.env_id === "Synthax-Goal-v0")
    .sort((a, b) => String(b.record.created || "").localeCompare(String(a.record.created || "")))
    .map((m) => ({
      driver: driverName(m.id),
      label: `Trained on ${m.record.map_name || "a map"}` + (Number.isFinite(m.record.steps) ? ` · ${formatSteps(m.record.steps)} steps` : ""),
    }));
}

export function slotChoices(models) {
  return [{ driver: BLANK, label: "Blank (does nothing)" }, ...trainedBots(models), { driver: NEW_BOT, label: "Train a new one" }];
}

// Whether row i shows the slot choices: a blank bot, or one given a trained bot from them.
export function isSlot(models, driver) {
  return driver === BLANK || trainedBots(models).some((b) => b.driver === driver);
}

// `{ bots, train }` after picking `value` for bot i: a new list, or the same one and train true
// for "Train a new one" (the slot stays as it was).
export function chooseSlot(bots, i, value) {
  if (value === NEW_BOT) return { bots, train: true };
  const next = [...bots];
  next[i] = value;
  return { bots: next, train: false };
}

// The panel's rows: the bot ids the server gives (extra1, ...) in order, with their colour.
export function botRows(drivers) {
  return drivers.map((driver, i) => ({ id: `extra${i + 1}`, driver, color: botColor(`extra${i + 1}`) }));
}

// The speed slider's steps in app.js (SPEEDS), and the few the console offers.
export const RANGE_SPEEDS = [0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 20];
export const SPEED_CHOICES = [
  { label: "Slow", value: 0.5 }, { label: "Normal", value: 1 }, { label: "Fast", value: 2 }, { label: "Very fast", value: 4 },
];

// The session a situation asks for: the junction at its traffic level.
export function situationRequest(situation, seed, driver) {
  return { scene: "junction", seed, driver, params: { seed, traffic_level: situation.traffic } };
}

// The situation of a frame, or null: only junction frames carry hud.traffic_level, and
// level 0 is in Advanced only.
export function situationOf(frame) {
  const traffic = frame && frame.hud ? frame.hud.traffic_level : undefined;
  return SITUATIONS.find((s) => s.traffic === traffic) || null;
}

// The driver card of a driver name, or null for drivers only Advanced offers.
export function driverChoice(name) {
  if (modelOfDriver(name)) return "model";
  const d = DRIVERS.find((x) => x.driver === name);
  return d ? d.id : null;
}

// The map check. A goal model's .json record says what it was trained on: a map hash (custom maps) or
// "junction". `here` is the map in use, from mapContext(scene id), or null when it is neither.
export const FIT_TEXT = {
  same: "trained on this map", junction: "trained on the junction", other: "trained on a different map", unknown: "map unknown",
};
export const MAP_WARNING = "This bot was trained on another map and will probably fail here";

// "junction", a map hash, or null for a model without a record.
export function trainedOn(model) {
  const r = model.record;
  if (!r) return null;
  if (typeof r.map_hash === "string" && r.map_hash) return r.map_hash;
  return r.map === "junction" || r.map_name === "junction" ? "junction" : null;
}

// The map of a scene id: the junction, a custom map (`upload:<hash>`, the first 16 digits of its hash), or null.
export function mapContext(sceneId) {
  if (sceneId === "junction") return { junction: true };
  const m = /^upload:([0-9a-f]{8,64})$/.exec(String(sceneId));
  return m ? { hash: m[1] } : null;
}

// { kind, match, text }: match is true, false, or null when the model's map is unknown.
export function mapFit(model, here) {
  const on = trainedOn(model);
  if (on === null) return { kind: "unknown", match: null, text: FIT_TEXT.unknown };
  if (on === "junction") return { kind: "junction", match: Boolean(here && here.junction), text: FIT_TEXT.junction };
  const same = Boolean(here && here.hash && (on.startsWith(here.hash) || here.hash.startsWith(on)));
  return { kind: same ? "same" : "other", match: same, text: same ? FIT_TEXT.same : FIT_TEXT.other };
}

// The warning for the driver chosen among `choices` ({ driver or value, match }), or "".
export function mapWarning(choices, driver) {
  const c = choices.find((x) => (x.driver ?? x.value) === driver);
  return c && c.match === false ? MAP_WARNING : "";
}

// Trained models that can drive the scene: { driver, label } for the picker. With `here` each label
// ends with what the model was trained on, models that match come first, and `match` is added.
export function trainedModels(models, here = null) {
  const out = drivable(models).filter((m) => m.kind !== "builtin").map((m) => {
    const fit = here ? mapFit(m, here) : null;
    return fit ? { driver: driverName(m.id), label: `${modelLabel(m)} · ${fit.text}`, match: fit.match } : { driver: driverName(m.id), label: modelLabel(m) };
  });
  return here ? [...out.filter((m) => m.match === true), ...out.filter((m) => m.match !== true)] : out;
}

// The picker's choices with the session's own model first when the list lacks it (a training
// run's model from Watch it now), so the picker never names a model that is not driving.
export function pickerChoices(choices, driver) {
  if (!modelOfDriver(driver) || choices.some((m) => m.driver === driver)) return choices;
  return [{ driver, label: modelOfDriver(driver) }, ...choices];
}

// The slider step for a speed, or -1 when the slider has no such step.
export function speedIndex(value) {
  return RANGE_SPEEDS.indexOf(value);
}

const STATUS_WORDS = {
  approaching: "Driving up to the junction",
  "stopped at the line, yielding to cross traffic": "Waiting for cross traffic",
  going: "Driving on",
  "clearing the junction": "Crossing the junction",
  arrived: "Arrived safely",
  "following the route": "Following the route",
  "slowing for a bend": "Slowing for a bend",
  "slowing for an obstacle ahead": "Slowing: something is in the way",
  "stopped, the route is blocked": "Stopped: the route is blocked",
};

// After an attempt ends: what happened, then what comes next. `retrying` is true while Keep trying
// will start the next attempt by itself.
export function endText(frame, retrying) {
  const outcome = outcomeOf({ ...frame, done: true });
  const what = outcome === "success" ? "Arrived safely" : outcome === "timeout" ? "Ran out of time"
    : frame.hud.collided_with === "wall" ? "Crashed into a wall" : "Crashed into another car";
  return `${what}. ${retrying ? "Trying again in a moment." : "Press Restart."}`;
}

// What is happening, for the status line: outcome first, then the driver's own words.
export function plainStatus(frame, retrying = false) {
  if (!frame) return "Getting ready";
  const hud = frame.hud || {};
  if (frame.driver_error) return "The model stopped working: " + frame.driver_error;
  if (hud.success || hud.collided_with || frame.done) return endText(frame, retrying);
  if (!frame.running) return frame.step === 0 ? "Ready: press Play" : "Paused";
  // A model followed from a training run names its checkpoint ("model after 120,000 steps").
  return STATUS_WORDS[frame.driver_status] || (frame.driver_status ? `Driving: ${frame.driver_status}` : "Driving");
}
