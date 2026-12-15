import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  MAX_SEED, RESTART_DELAY, defaultOn, failed, halt, newLoop, nextSeed, observe, outcomeOf, setOn, triesText, trying,
} from "../../src/synthax/server/static/js/keeptrying.js";

const crash = (o = {}) => ({ step: 120, seed: 7, running: false, done: true, hud: { collided_with: "wall" }, ...o });
const going = (o = {}) => ({ step: 40, seed: 7, running: true, done: false, hud: {}, ...o });

test("it is on for a trained model or a blank bot and off for the expert", () => {
  assert.equal(defaultOn("model:run:app-x"), true);
  assert.equal(defaultOn("model:npz:goal"), true);
  assert.equal(defaultOn("blank"), true);
  for (const d of ["oracle", "path", "random", "zero", "", null, undefined]) assert.equal(defaultOn(d), false, String(d));
});

test("an attempt ends in success, collision (which outranks success) or timeout", () => {
  assert.equal(outcomeOf(going()), null);
  assert.equal(outcomeOf(null), null);
  assert.equal(outcomeOf(crash()), "collision");
  assert.equal(outcomeOf(crash({ hud: { success: true } })), "success");
  assert.equal(outcomeOf(crash({ hud: { success: true, collided_with: "bot1" } })), "collision");
  assert.equal(outcomeOf(crash({ hud: {} })), "timeout");
});

test("the end banner stays 1.5 s, then the next attempt starts on the next seed", () => {
  let out = observe(newLoop(true), going(), 0);
  assert.deepEqual([out.action, out.wait], [null, null]);
  out = observe(out.loop, crash(), 10_000);
  assert.deepEqual([out.action, out.wait, out.loop.attempt], [null, RESTART_DELAY, 1]);
  out = observe(out.loop, crash(), 10_900); // the same end seen again: still waiting for the rest of the delay
  assert.deepEqual([out.action, out.wait], [null, 600]);
  out = observe(out.loop, crash(), 10_000 + RESTART_DELAY);
  assert.deepEqual(out.action, { type: "restart", seed: 8 });
  assert.equal(out.loop.attempt, 2);
  assert.equal(out.loop.pending, true);
});

test("after a restart, frames of the finished attempt are ignored until the new one shows", () => {
  let out = observe(newLoop(true), crash(), 0);
  out = observe(out.loop, crash(), RESTART_DELAY);
  assert.ok(out.loop.pending);
  out = observe(out.loop, crash(), RESTART_DELAY + 50); // a late frame of the old attempt
  assert.deepEqual([out.action, out.wait, out.loop.pending, out.loop.attempt], [null, null, true, 2]);
  out = observe(out.loop, going({ step: 0, seed: 8, running: false, done: false }), RESTART_DELAY + 300);
  assert.equal(out.loop.pending, false);
  assert.equal(out.loop.step, 0);
  out = observe(out.loop, going({ step: 5, seed: 8 }), RESTART_DELAY + 400);
  assert.deepEqual([out.action, out.loop.attempt], [null, 2]);
});

test("the tally counts each attempt once, by how it ended", () => {
  let loop = newLoop(true), now = 0;
  const finish = (frame) => {
    let out = observe(loop, frame, now);
    out = observe(out.loop, frame, now); // seen twice (the stream and the reply)
    out = observe(out.loop, frame, now + RESTART_DELAY);
    now += 5000;
    out = observe(out.loop, going({ step: 0, running: false, seed: frame.seed + 1 }), now); // the next attempt shows
    loop = out.loop;
    return out;
  };
  finish(crash({ seed: 1 }));
  finish(crash({ seed: 2, hud: { success: true } }));
  finish(crash({ seed: 3, hud: {} }));
  finish(crash({ seed: 4 }));
  assert.deepEqual(loop.tally, { success: 1, collision: 2, timeout: 1 });
  assert.equal(loop.attempt, 5);
  assert.deepEqual(triesText(loop), { attempt: "Attempt 5", tally: "1 arrived · 2 crashed · 1 timed out" });
});

test("with the switch off nothing is counted and nothing restarts", () => {
  const out = observe(newLoop(false), crash(), 0);
  assert.deepEqual([out.action, out.wait, out.loop.tally], [null, null, { success: 0, collision: 0, timeout: 0 }]);
  assert.equal(triesText(newLoop(false)), null);
  assert.equal(triesText(setOn(newLoop(false), true)).attempt, "Attempt 1");
});

test("switching on after an attempt ended starts the wait for the next one", () => {
  const loop = setOn(observe(newLoop(false), crash(), 0).loop, true);
  const out = observe(loop, crash(), 100);
  assert.deepEqual([out.wait, out.loop.tally.collision], [RESTART_DELAY, 1]);
});

test("Pause or Space stops the loop: the end is counted, but nothing restarts", () => {
  let out = observe(newLoop(true), crash(), 0);
  const stopped = halt(out.loop); // pressed during the banner
  out = observe(stopped, crash(), RESTART_DELAY + 500);
  assert.deepEqual([out.action, out.wait, out.loop.tally.collision, trying(out.loop)], [null, null, 1, false]);
  out = observe(halt(newLoop(true)), crash({ step: 10 }), 0); // stopped mid-attempt, which then ended
  assert.deepEqual([out.action, out.loop.tally.collision], [null, 1]);
});

test("Play after a stop lets the loop go on", () => {
  let out = observe(halt(newLoop(true)), going({ step: 3 }), 0);
  assert.equal(out.loop.halted, false);
  out = observe(out.loop, crash(), 1000);
  assert.equal(out.wait, RESTART_DELAY);
});

test("a stop does not block the next restart attempt that is already pending", () => {
  let out = observe(newLoop(true), crash(), 0);
  out = observe(out.loop, crash(), RESTART_DELAY);
  out = observe(halt(out.loop), going({ step: 0, running: false, done: false }), RESTART_DELAY + 100);
  assert.deepEqual([out.loop.pending, out.loop.attempt, out.loop.halted], [false, 2, true]);
});

test("Restart starts over: attempt 1, an empty tally, the switch kept", () => {
  let out = observe(newLoop(true), crash(), 0);
  out = observe(out.loop, crash(), RESTART_DELAY);
  out = observe(out.loop, going({ step: 0, running: false, done: false, seed: 8 }), 2000);
  out = observe(out.loop, going({ step: 60, seed: 8 }), 3000);
  out = observe(halt(out.loop), going({ step: 0, running: false, done: false, seed: 8 }), 4000); // Restart pressed
  assert.deepEqual([out.loop.attempt, out.loop.tally, out.loop.on, out.loop.halted], [1, { success: 0, collision: 0, timeout: 0 }, true, false]);
  assert.equal(observe(newLoop(false), going({ step: 0 }), 0).loop.on, false);
});

test("a restart that fails stops the loop", () => {
  const out = observe(newLoop(true), crash(), 0);
  const pending = observe(out.loop, crash(), RESTART_DELAY).loop;
  const stopped = failed(pending);
  assert.deepEqual([stopped.pending, stopped.halted, trying(stopped)], [false, true, false]);
});

test("seeds go up by one and wrap at the largest", () => {
  assert.equal(nextSeed(0), 1);
  assert.equal(nextSeed(50_000), 50_001);
  assert.equal(nextSeed(MAX_SEED), 0);
  assert.equal(nextSeed(undefined), 0);
  assert.equal(nextSeed(-3), 0);
});

test("the console has the switch and the line, and app.js runs the attempt command", () => {
  const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
  const html = readFileSync(new URL("index.html", STATIC), "utf8"), app = readFileSync(new URL("app.js", STATIC), "utf8");
  const shell = readFileSync(new URL("js/shell.js", STATIC), "utf8");
  assert.ok(html.includes('id="c-keep"') && html.includes('id="tries"'));
  assert.match(app, /c === "attempt"/);
  assert.match(app, /cmd: "seed", seed/);
  assert.match(app, /synthax:attempt-failed/);
  assert.match(shell, /startKeepTrying\(doc, win\)/);
});
