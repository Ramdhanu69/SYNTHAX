// Demo mode: plays the playlist (GET /api/demo) one episode after another, with captions
// and a progress bar. The sequencing is a pure state machine; the page starts the sessions.
//
// loading --first frame of the new session--> playing --episode done--> holding
// holding --HOLD seconds--> loading the next entry (after the last, the first again).
// An episode that runs longer than MAX_EPISODE wall seconds is cut short.

export const HOLD = 3; // s on the final frame before the next entry
export const MAX_EPISODE = 60; // s of wall time
export const LOAD_TIMEOUT = 15; // s to wait for a session before skipping the entry

// The POST /api/sessions body for a playlist entry.
export function requestFor(entry) {
  return { scene: entry.scene, params: { seed: entry.seed, traffic_level: entry.traffic_level }, seed: entry.seed, driver: "oracle" };
}

function load(state, index) {
  return {
    state: { ...state, index, phase: "loading", clock: 0, startDistance: null, progress: 0 },
    action: { type: "load", request: requestFor(state.entries[index]) },
  };
}

// The first transition loads entry 0. Returns { state, action } like demoStep.
export function startDemo(entries) {
  if (!entries.length) throw new Error("the demo playlist is empty");
  return load({ entries, index: 0 }, 0);
}

// Advance by `dt` wall seconds with the latest frame of the entry's session (or null).
// `action` is null or { type: "load", request }.
export function demoStep(state, frame, dt) {
  const clock = state.clock + dt;
  const next = () => load(state, (state.index + 1) % state.entries.length);
  if (state.phase === "loading") {
    if (frame && frame.step === 0) return { state: { ...state, phase: "playing", clock: 0, startDistance: frame.hud.goal_distance, progress: 0 }, action: { type: "play" } };
    return clock > LOAD_TIMEOUT ? next() : { state: { ...state, clock }, action: null };
  }
  if (state.phase === "playing") {
    const progress = frame ? episodeProgress(state.startDistance, frame) : state.progress;
    if ((frame && frame.done) || clock > MAX_EPISODE) return { state: { ...state, phase: "holding", clock: 0, progress: 1 }, action: null };
    return { state: { ...state, clock, progress }, action: null };
  }
  return clock >= HOLD ? next() : { state: { ...state, clock }, action: null };
}

// How far along the route the ego is: 1 - goal distance / goal distance at the start.
export function episodeProgress(startDistance, frame) {
  if (frame.done) return 1;
  const d = frame.hud.goal_distance;
  if (!(startDistance > 0) || d === null || d === undefined) return 0;
  return Math.max(0, Math.min(1, 1 - d / startDistance));
}

export function captionFor(state) {
  const e = state.entries[state.index];
  return { title: e.title, caption: e.caption, counter: `${state.index + 1} / ${state.entries.length}`, category: e.category };
}
