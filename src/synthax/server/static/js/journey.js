// The Learning journey: a training run's milestone models (untrained, each stage passed, final)
// replayed two at a time on the same seed in the compare view, with captions, and the report
// card's evaluation request. Pure; trainview.js does the DOM.

import { formatSteps, pctText } from "./training.js";

export const REPORT_EPISODES = 50;
export const PAUSE_MS = 2500; // between one pair finishing and the next starting

export function milestoneTitle(m) {
  if (m.label === "untrained") return "Untrained";
  if (m.label === "final") return "Final";
  const s = /^stage_(\w+)$/.exec(m.label);
  return s ? `Ready for stage ${s[1]}` : m.label;
}

// A milestone's list heading: title, steps and, only when it has one, its success rate.
export function milestoneHeading(m) {
  const parts = [milestoneTitle(m), `${formatSteps(m.step)} steps`];
  if (m.stage_success !== null && m.stage_success !== undefined) parts.push(pctText(m.stage_success));
  return parts.join(" · ");
}

// What a milestone shows, in plain words, with its success rate where it has one.
export function milestoneCaption(m) {
  const steps = formatSteps(m.step);
  if (m.label === "untrained") return "Before any training: it has never driven, so its moves are close to random.";
  const rate = m.stage_success === null || m.stage_success === undefined ? null : pctText(m.stage_success);
  if (m.label === "final") {
    return `At the end, after ${steps} steps, at stage ${m.stage}` + (rate ? `: ${rate} of its recent tries reached the goal.` : ".");
  }
  const next = /^stage_(\w+)$/.exec(m.label);
  return `After ${steps} steps it passed stage ${m.stage}` + (rate ? ` (${rate} of its last tries reached the goal)` : "") +
    (next ? ` and moved on to stage ${next[1]}.` : ".");
}

// Consecutive milestones side by side: (untrained, next), (next, the one after), ...
export function journeyPairs(milestones) {
  const out = [];
  for (let i = 0; i + 1 < milestones.length; i++) out.push({ a: milestones[i], b: milestones[i + 1] });
  return out;
}

// Phases: empty (fewer than two milestones), ready, playing (a pair is in the compare view),
// between (it finished; the next starts after PAUSE_MS), finished.
export function makeJourney(milestones) {
  const pairs = journeyPairs(milestones);
  return { pairs, index: 0, phase: pairs.length ? "ready" : "empty" };
}

// `{ state, show }`: show is the pair to load into the compare view now, or null.
export function journeyReduce(state, ev) {
  const none = { state, show: null };
  if (state.phase === "empty") return none;
  const play = (index) => ({ state: { ...state, index, phase: "playing" }, show: state.pairs[index] });
  switch (ev.type) {
    case "start":
      return play(0);
    case "done":
      if (state.phase !== "playing") return none;
      return { state: { ...state, phase: state.index + 1 < state.pairs.length ? "between" : "finished" }, show: null };
    case "next":
      if (state.phase !== "playing" && state.phase !== "between") return none;
      return state.index + 1 < state.pairs.length ? play(state.index + 1) : { state: { ...state, phase: "finished" }, show: null };
    case "stop":
      return { state: { ...state, index: 0, phase: "ready" }, show: null };
    default:
      return none;
  }
}

export function pairCaption(state) {
  const { a, b } = state.pairs[state.index];
  return `Part ${state.index + 1} of ${state.pairs.length}, same road and seed. Left: ${milestoneTitle(a)}. ` +
    `Right: ${milestoneTitle(b)}. ${milestoneCaption(b)}`;
}

// The synthax:compare event's detail for the current pair; `info` is GET /api/train/milestones.
export function compareDetail(info, state) {
  const { a, b } = state.pairs[state.index];
  return {
    scene: info.scene, seed: info.seed, traffic: info.params ? info.params.traffic_level : null,
    models: { a: a.model, b: b.model }, labels: { a: milestoneTitle(a), b: milestoneTitle(b) }, caption: pairCaption(state),
  };
}

// The model graded by the report card: the final milestone, else the newest.
export function reportModel(info) {
  const ms = info.milestones || [];
  return (ms.find((m) => m.label === "final") || ms[ms.length - 1] || {}).model || null;
}

export function expertOf(info) {
  return info.kind === "junction" ? "oracle" : "path";
}

// POST /api/eval for the report card: the trained bot against random, do-nothing and the
// expert on REPORT_EPISODES seeds from the journey's seed.
export function reportRequest(info) {
  const where = info.kind === "junction" ? { scene: "junction" } : { map: info.map };
  return { models: [reportModel(info), "random", "zero", expertOf(info)], ...where, episodes: REPORT_EPISODES, seed_start: info.seed };
}

export function reportNames(info) {
  return {
    [reportModel(info)]: "Your trained bot", random: "Random driver", zero: "Does nothing",
    path: "Expert (follows the route, if the map has one)", oracle: "Expert (knows the junction rules)",
  };
}
