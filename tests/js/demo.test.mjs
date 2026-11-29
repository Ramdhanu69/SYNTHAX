import test from "node:test";
import assert from "node:assert/strict";
import {
  requestFor, startDemo, demoStep, episodeProgress, captionFor, HOLD, MAX_EPISODE, LOAD_TIMEOUT,
} from "../../src/synthax/server/static/js/demo.js";

const ENTRIES = [
  { scene: "junction", seed: 40000, traffic_level: 1, category: "clean", title: "Clean crossing", caption: "Goes straight." },
  { scene: "junction", seed: 40055, traffic_level: 1, category: "long_wait", title: "Long wait", caption: "Waits." },
];
const frame = (step, goal, done = false) => ({ step, done, hud: { goal_distance: goal } });

test("an entry becomes an oracle session request", () => {
  assert.deepEqual(requestFor(ENTRIES[1]), { scene: "junction", params: { seed: 40055, traffic_level: 1 }, seed: 40055, driver: "oracle" });
});

test("the demo loads, plays to the end, holds, then loads the next entry", () => {
  let { state, action } = startDemo(ENTRIES);
  assert.deepEqual([state.phase, state.index, action.type, action.request.seed], ["loading", 0, "load", 40000]);
  ({ state, action } = demoStep(state, frame(5, 3), 0.1)); // a frame of the old session
  assert.deepEqual([state.phase, action], ["loading", null]);
  ({ state, action } = demoStep(state, frame(0, 8), 0.1));
  assert.deepEqual([state.phase, action.type, state.startDistance], ["playing", "play", 8]);
  ({ state, action } = demoStep(state, frame(100, 2), 0.1));
  assert.equal(state.progress, 0.75);
  ({ state, action } = demoStep(state, frame(200, 0.3, true), 0.1));
  assert.deepEqual([state.phase, state.progress], ["holding", 1]);
  ({ state, action } = demoStep(state, frame(200, 0.3, true), HOLD - 0.5));
  assert.equal(action, null);
  ({ state, action } = demoStep(state, frame(200, 0.3, true), 0.6));
  assert.deepEqual([state.phase, state.index, action.request.seed], ["loading", 1, 40055]);
});

test("after the last entry it starts again from the first", () => {
  let { state } = startDemo(ENTRIES);
  state = { ...state, index: 1, phase: "holding", clock: 0 };
  const out = demoStep(state, null, HOLD);
  assert.deepEqual([out.state.index, out.action.request.seed], [0, 40000]);
});

test("stuck episodes and sessions that never load are skipped", () => {
  let { state } = startDemo(ENTRIES);
  let out = demoStep(state, null, LOAD_TIMEOUT + 1);
  assert.deepEqual([out.state.index, out.action.type], [1, "load"]);
  state = demoStep(startDemo(ENTRIES).state, frame(0, 8), 0.1).state;
  out = demoStep(state, frame(50, 5), MAX_EPISODE + 1);
  assert.equal(out.state.phase, "holding");
});

test("progress follows the goal distance and is 1 when done", () => {
  assert.equal(episodeProgress(8, frame(1, 4)), 0.5);
  assert.equal(episodeProgress(8, frame(1, 9)), 0);
  assert.equal(episodeProgress(8, frame(1, 4, true)), 1);
  assert.equal(episodeProgress(null, frame(1, 4)), 0);
});

test("captions name the entry and its place", () => {
  const { state } = startDemo(ENTRIES);
  assert.deepEqual(captionFor(state), { title: "Clean crossing", caption: "Goes straight.", counter: "1 / 2", category: "clean" });
  assert.throws(() => startDemo([]), /empty/);
});
