import test from "node:test";
import assert from "node:assert/strict";
import {
  makeSync, syncReduce, elapsed, keyEvent, sessionRequest, clockText, outcomeOf, MAX_STEP, SPEEDS,
} from "../../src/synthax/server/static/js/compare.js";

const DT = 0.1;
const frame = (step, done = false, hud = {}) => ({ step, done, hud });

function run(state, ...events) {
  let commands = [];
  for (const ev of events) {
    const out = syncReduce(state, ev);
    state = out.state;
    commands = out.commands;
  }
  return { state, commands };
}

function ready() {
  return run(makeSync(DT), { type: "load" }, { type: "loaded", side: "a", frame: frame(0), dt: DT }, { type: "loaded", side: "b", frame: frame(0), dt: DT }).state;
}

test("both sides must load before play: a synchronised start", () => {
  let { state } = run(makeSync(DT), { type: "load" }, { type: "loaded", side: "a", frame: frame(0) });
  assert.equal(state.phase, "loading");
  state = syncReduce(state, { type: "play", now: 0 }).state;
  assert.equal(state.phase, "loading");
  state = syncReduce(state, { type: "loaded", side: "b", frame: frame(0) }).state;
  assert.equal(state.phase, "ready");
  state = syncReduce(state, { type: "play", now: 5 }).state;
  assert.equal(state.phase, "running");
  assert.equal(state.t0, 5);
  assert.equal(syncReduce(makeSync(), { type: "loaded", side: "a", frame: frame(0) }).state.phase, "idle");
});

test("the shared clock asks both sides for the same target step", () => {
  let { state, commands } = run(ready(), { type: "play", now: 10 }, { type: "tick", now: 10.35 });
  assert.deepEqual(commands, [{ side: "a", body: { cmd: "step", n: 3 } }, { side: "b", body: { cmd: "step", n: 3 } }]);
  // No second request while one is in flight.
  ({ state, commands } = run(state, { type: "tick", now: 10.5 }));
  assert.deepEqual(commands, []);
  // A answers first; it is asked to catch up, B is still busy.
  ({ state, commands } = run(state, { type: "frame", side: "a", frame: frame(3) }, { type: "tick", now: 10.52 }));
  assert.deepEqual(commands, [{ side: "a", body: { cmd: "step", n: 2 } }]);
  ({ state } = run(state, { type: "frame", side: "b", frame: frame(3) }));
  assert.equal(state.b.step, 3);
  // A late, out-of-order answer never moves a side back.
  ({ state } = run(state, { type: "frame", side: "b", frame: frame(2) }));
  assert.equal(state.b.step, 3);
});

test("speed keeps the clock continuous and large gaps are capped", () => {
  let { state } = run(ready(), { type: "play", now: 0 }, { type: "speed", value: 4, now: 1 });
  assert.equal(state.base, 1);
  assert.ok(Math.abs(elapsed(state, 2) - 5) < 1e-9);
  const { commands } = syncReduce(state, { type: "tick", now: 1000 });
  assert.equal(commands[0].body.n, MAX_STEP);
});

test("pause freezes the clock and step advances both by one", () => {
  let { state } = run(ready(), { type: "play", now: 0 }, { type: "pause", now: 0.25 });
  assert.equal(state.phase, "paused");
  assert.equal(elapsed(state, 99), 0.25);
  assert.deepEqual(syncReduce(state, { type: "tick", now: 99 }).commands, []);
  let commands;
  ({ state, commands } = run(state, { type: "step" }));
  assert.deepEqual(commands.map((c) => c.body), [{ cmd: "step", n: 1 }, { cmd: "step", n: 1 }]);
  assert.deepEqual(syncReduce(state, { type: "step" }).commands, []); // busy until both answer
  ({ state, commands } = run(state, { type: "frame", side: "a", frame: frame(1) }, { type: "frame", side: "b", frame: frame(1) }, { type: "step" }));
  assert.deepEqual(commands.map((c) => c.body.n), [1, 1]);
  assert.equal(state.base, 2 * DT);
});

test("a finished side waits for the other; both finished is done", () => {
  let { state, commands } = run(ready(), { type: "play", now: 0 }, { type: "tick", now: 0.2 },
    { type: "frame", side: "a", frame: frame(2, true, { success: true }) }, { type: "frame", side: "b", frame: frame(2) }, { type: "tick", now: 0.5 });
  assert.equal(state.a.outcome, "goal");
  assert.deepEqual(commands, [{ side: "b", body: { cmd: "step", n: 3 } }]);
  ({ state } = run(state, { type: "frame", side: "b", frame: frame(4, true, { collided_with: "bot_1" }) }));
  assert.equal(state.phase, "done");
  assert.equal(state.b.outcome, "collision");
  assert.equal(syncReduce(state, { type: "play", now: 1 }).state.phase, "done");
});

test("reset restarts both from ready, and errors free a side", () => {
  let { state, commands } = run(ready(), { type: "play", now: 0 }, { type: "tick", now: 0.3 }, { type: "error", side: "a" });
  assert.equal(state.a.busy, false);
  ({ state, commands } = run(state, { type: "reset" }));
  assert.equal(state.phase, "ready");
  assert.deepEqual(commands, [{ side: "a", body: { cmd: "reset" } }, { side: "b", body: { cmd: "reset" } }]);
  assert.equal(elapsed(state, 50), 0);
  assert.equal(syncReduce(makeSync(), { type: "reset" }).commands.length, 0);
  assert.equal(syncReduce(state, { type: "close" }).state.phase, "idle");
});

test("keys match the demo view", () => {
  const s = { ...makeSync(), speed: 1 };
  assert.deepEqual(keyEvent(s, "toggle-play", 3), { type: "toggle", now: 3 });
  assert.equal(keyEvent(s, "step-forward", 0).type, "step");
  assert.equal(keyEvent(s, "reset", 0).type, "reset");
  assert.equal(keyEvent(s, "faster", 0).value, 2);
  assert.equal(keyEvent(s, "slower", 0).value, 0.5);
  assert.equal(keyEvent({ ...s, speed: SPEEDS.at(-1) }, "faster", 0), null);
  assert.equal(keyEvent(s, "next-view", 0), null);
  let { state } = run(ready(), keyEvent(s, "toggle-play", 1));
  assert.equal(state.phase, "running");
  state = syncReduce(state, keyEvent(state, "toggle-play", 2)).state;
  assert.equal(state.phase, "paused");
});

test("requests, outcomes and the clock text", () => {
  assert.deepEqual(sessionRequest("junction", 7, 2, "npz:x"), { scene: "junction", seed: 7, driver: "model:npz:x", params: { seed: 7, traffic_level: 2 } });
  assert.deepEqual(sessionRequest("file:corridor", 7, 2, "zero"), { scene: "file:corridor", seed: 7, driver: "model:zero" });
  assert.equal(outcomeOf({ done: true, hud: {} }), "time out");
  assert.equal(outcomeOf({ done: false, hud: {}, driver_error: "boom" }), "model error");
  assert.equal(outcomeOf({ done: false, hud: {} }), null);
  assert.equal(clockText({ ...ready(), base: 1.25 }, 0), "1.3 s · 1x · ready");
});
