// The Drone screen's console in plain words: scene cards, who flies, speeds, the session request,
// the seed box, the status line and the HUD readout. Pure; droneview.js does the DOM.

export const DRONE_SCENES = [
  { id: "field_easy", title: "Obstacle field, easy", text: "A few pillars and walls between the start and the goal." },
  { id: "field_dense", title: "Obstacle field, dense", text: "Many pillars and walls; the way through is narrow." },
  { id: "tunnel", title: "Tunnel", text: "A bending tunnel with rings and blocks to slip through." },
];

export const SPEEDS = [0.5, 1, 2, 4];
export const MAX_SEED = 2 ** 31 - 1;

export function speedLabel(v) {
  return v === 0.5 ? "Half speed" : v === 1 ? "Real time" : `${v}x faster`;
}

export const DRONE_ENV_ID = "Synthax-Drone-v0";

// A trained drone model: it fits the drone, and its sidecar record (models/<run>.json, written by
// scripts/train_drone.py) says it was trained as a drone with this observation size.
export function isDroneModel(m) {
  const r = m.record;
  return Boolean(m.compatible && m.kind !== "builtin" && r && r.env_id === DRONE_ENV_ID && m.manifest && r.obs_dim === m.manifest.obs_dim);
}

// "Who flies?" options from GET /api/models?scene=drone: the autopilot, every trained drone model
// (in the registry's order) with the curriculum stage it reached, else one disabled line saying
// none is trained yet, then random.
export function driverOptions(models = []) {
  const fit = models.filter(isDroneModel);
  const trained = fit.length
    ? fit.map((m) => ({
      value: `model:${m.id}`,
      label: `A trained model: ${m.name || m.id}${m.record.stage ? ` (reached stage ${m.record.stage})` : ""}`,
    }))
    : [{ value: "", label: "A trained model (no drone model trained yet)", disabled: true }];
  return [{ value: "autopilot", label: "Autopilot" }, ...trained, { value: "random", label: "Random" }];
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
