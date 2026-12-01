// The A/B compare view's logic: two sessions of the same scene and seed, driven by two
// models, kept in step by one shared clock. Pure.
//
// Phases: idle -> loading -> ready (both sessions loaded) -> running <-> paused -> done
// (both episodes over). Play is refused until both sides are loaded, so they start
// together. While running, the clock's time (`elapsed`) sets a target step, and each side
// that is behind, done with its previous request and not finished gets one "step n"
// command; a side never has two requests in flight. `syncReduce(state, event)` returns
// `{ state, commands }` with commands `{ side, body }` for POST .../control.

export const SIDES = ["a", "b"];
export const SPEEDS = [0.25, 0.5, 1, 2, 4, 8];
export const MAX_STEP = 3000; // the server's cap for one step command

const side = () => ({ loaded: false, step: 0, done: false, busy: false, outcome: null });

export function makeSync(dt = 1 / 30) {
  return { phase: "idle", dt, speed: 1, base: 0, t0: 0, a: side(), b: side() };
}

// Seconds on the shared clock at `now` (s).
export function elapsed(state, now) {
  return state.phase === "running" ? state.base + (now - state.t0) * state.speed : state.base;
}

export function outcomeOf(frame) {
  const h = frame.hud || {};
  if (h.success) return "goal";
  if (h.collided_with) return "collision";
  if (frame.driver_error) return "model error";
  return frame.done ? "time out" : null;
}

// Step commands for the sides behind the clock's target step at time `t`.
function due(state, t) {
  const target = Math.floor(t / state.dt + 1e-9);
  const commands = [];
  const next = { ...state };
  for (const s of SIDES) {
    const v = state[s];
    if (v.loaded && !v.done && !v.busy && v.step < target) {
      commands.push({ side: s, body: { cmd: "step", n: Math.min(MAX_STEP, target - v.step) } });
      next[s] = { ...v, busy: true };
    }
  }
  return { state: next, commands };
}

const both = (state, pred) => SIDES.every((s) => pred(state[s]));

export function syncReduce(state, ev) {
  const none = { state, commands: [] };
  switch (ev.type) {
    case "load":
      return { state: { ...makeSync(state.dt), speed: state.speed, phase: "loading" }, commands: [] };
    case "loaded": {
      if (state.phase !== "loading") return none;
      const next = { ...state, dt: ev.dt || state.dt, [ev.side]: { ...side(), loaded: true, step: ev.frame.step, done: ev.frame.done } };
      return { state: both(next, (v) => v.loaded) ? { ...next, phase: "ready", base: 0 } : next, commands: [] };
    }
    case "frame": {
      const v = state[ev.side];
      if (!v.loaded) return none;
      const next = { ...state, [ev.side]: { ...v, busy: false, step: Math.max(v.step, ev.frame.step), done: ev.frame.done, outcome: outcomeOf(ev.frame) } };
      if (both(next, (x) => x.done)) {
        next.phase = "done";
        next.base = Math.max(next.a.step, next.b.step) * next.dt;
      }
      return { state: next, commands: [] };
    }
    case "error":
      return { state: { ...state, [ev.side]: { ...state[ev.side], busy: false } }, commands: [] };
    case "play":
      if (state.phase !== "ready" && state.phase !== "paused") return none;
      return { state: { ...state, phase: "running", t0: ev.now }, commands: [] };
    case "pause":
      if (state.phase !== "running") return none;
      return { state: { ...state, phase: "paused", base: elapsed(state, ev.now) }, commands: [] };
    case "toggle":
      return syncReduce(state, { ...ev, type: state.phase === "running" ? "pause" : "play" });
    case "tick":
      return state.phase === "running" ? due(state, elapsed(state, ev.now)) : none;
    case "step": {
      if (state.phase !== "ready" && state.phase !== "paused") return none;
      if (SIDES.some((s) => state[s].busy)) return none;
      const base = (Math.max(state.a.step, state.b.step) + 1) * state.dt;
      return due({ ...state, phase: "paused", base }, base);
    }
    case "speed": {
      const base = elapsed(state, ev.now);
      return { state: { ...state, speed: ev.value, base, t0: ev.now }, commands: [] };
    }
    case "reset": {
      if (!both(state, (v) => v.loaded)) return none;
      const next = { ...state, phase: "ready", base: 0 };
      for (const s of SIDES) next[s] = { ...side(), loaded: true, busy: true };
      return { state: next, commands: SIDES.map((s) => ({ side: s, body: { cmd: "reset" } })) };
    }
    case "close":
      return { state: makeSync(state.dt), commands: [] };
    default:
      return none;
  }
}

// The event for a demo-view keyboard command (viewmode.js), or null.
export function keyEvent(state, command, now) {
  if (command === "toggle-play") return { type: "toggle", now };
  if (command === "step-forward") return { type: "step", now };
  if (command === "reset") return { type: "reset", now };
  if (command === "faster" || command === "slower") {
    const i = SPEEDS.indexOf(state.speed) + (command === "faster" ? 1 : -1);
    return i >= 0 && i < SPEEDS.length ? { type: "speed", value: SPEEDS[i], now } : null;
  }
  return null;
}

// The POST /api/sessions body of one side.
export function sessionRequest(scene, seed, trafficLevel, model) {
  const req = { scene, seed, driver: "model:" + model };
  if (scene === "junction") req.params = { seed, traffic_level: trafficLevel };
  else if (scene === "level") req.params = { seed };
  return req;
}

export function clockText(state, now) {
  const t = elapsed(state, now);
  return `${t.toFixed(1)} s · ${state.speed}x · ${state.phase}`;
}
