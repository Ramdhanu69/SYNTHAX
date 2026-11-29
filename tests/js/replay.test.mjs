import test from "node:test";
import assert from "node:assert/strict";
import {
  extractMarkers, markerFraction, stepIndex, framesFromTrace, NEAR_MISS, makePlayer, advancePlayer, playerCommand, seek, RATES,
} from "../../src/synthax/server/static/js/replay.js";

test("the player runs at the trace's pace and stops at the end", () => {
  let p = makePlayer(10, 0.1);
  p = advancePlayer(p, 0.35);
  assert.equal(p.index, 3);
  assert.ok(Math.abs(p.acc - 0.05) < 1e-9);
  p = advancePlayer(p, 5);
  assert.deepEqual([p.index, p.playing], [9, false]);
  assert.equal(advancePlayer(p, 1), p, "a stopped player stays put");
  p = playerCommand(p, "toggle-play");
  assert.deepEqual([p.index, p.playing], [0, true], "playing again from the end restarts");
});

test("player commands: steps pause, reset rewinds, speed moves along the rates", () => {
  let p = advancePlayer(makePlayer(5, 0.1), 0.2);
  p = playerCommand(p, "step-forward");
  assert.deepEqual([p.index, p.playing], [3, false]);
  p = playerCommand(playerCommand(p, "step-back"), "step-back");
  assert.equal(p.index, 1);
  assert.equal(playerCommand(p, "reset").index, 0);
  assert.equal(playerCommand(p, "faster").rate, 2);
  let slow = p;
  for (let i = 0; i < 9; i++) slow = playerCommand(slow, "slower");
  assert.equal(slow.rate, RATES[0]);
  assert.equal(playerCommand(p, "next-view"), p);
  assert.deepEqual([seek(p, 99).index, seek(p, -3).index, seek(p, 2).playing], [4, 0, false]);
  assert.equal(advancePlayer({ ...makePlayer(5, 0.1), rate: 2 }, 0.1).index, 2);
});
import { detectObjects, nearestPoint } from "../../src/synthax/server/static/js/objects.js";

const N = Math.PI / 2;
// The ego drives north at 1 m/s (dt 0.1); bot1 crosses close by, comes back, then collides.
function trace() {
  const frames = [];
  const bot = [[2, 0], [0.5, 0.3], [0.45, 0.4], [1.5, 0.5], [0.55, 0.6], [0.3, 0.7]];
  for (let k = 0; k < 6; k++) {
    frames.push({ step: k, poses: { ego: [0, 0.1 * k, N], bot1: [...bot[k], -N], gone: [1010, 0, 0] }, events: [] });
  }
  frames[5].events.push({ type: "collision", with: "bot1" });
  return { scene: "junction_1_level1", dt: 0.1, frames };
}

test("markers: a near miss when a car first comes close, again after it parts, and the collision", () => {
  const m = extractMarkers(trace());
  assert.deepEqual(m.map((x) => [x.index, x.type]), [[1, "near-miss"], [4, "near-miss"], [5, "collision"]]);
  assert.match(m[0].label, /bot1 0\.\d\d m/);
  assert.equal(m[2].label, "collision with bot1");
  assert.ok(NEAR_MISS > 0.5);
});

test("a goal event is a marker; despawned vehicles never are", () => {
  const t = trace();
  t.frames = t.frames.slice(0, 1);
  t.frames[0].events.push({ type: "goal" });
  t.frames[0].poses.gone = [1000.1, 0.05, 0];
  assert.deepEqual(extractMarkers(t).map((x) => x.type), ["goal"]);
});

test("scrubber positions and steps stay in range", () => {
  assert.equal(markerFraction(5, 11), 0.5);
  assert.equal(markerFraction(0, 1), 0);
  assert.equal(stepIndex(0, -1, 10), 0);
  assert.equal(stepIndex(9, 1, 10), 9);
  assert.equal(stepIndex(3, 1, 10), 4);
});

test("frames rebuilt from a trace carry velocities, objects and the outcome", () => {
  const scene = { ego: { type: "car" }, actors: [{ id: "bot1", type: "car" }], obstacles: [], overlays: { intent: "left" } };
  const frames = framesFromTrace(trace(), scene);
  assert.equal(frames.length, 6);
  const f = frames[2];
  assert.ok(Math.abs(f.ego.speed - 1) < 1e-9 && Math.abs(f.time - 0.2) < 1e-12);
  assert.deepEqual(f.vehicles.find((v) => v.id === "ego").size, [0.25, 0.12]);
  assert.equal(f.vehicles.find((v) => v.id === "gone").active, false);
  assert.deepEqual(f.objects.map((o) => o.id), ["bot1"]);
  assert.equal(f.hud.intent, "left");
  assert.equal(frames[4].hud.collided_with, null);
  assert.equal(frames[5].hud.collided_with, "bot1");
  assert.ok(frames[5].done && !frames[0].done);
});

test("the JS detection matches the server's synthetic cases", () => {
  const head = detectObjects([0, 0, 0, 1, 0], [["bot", "car", 3, 0, -1, 0]])[0];
  assert.deepEqual([head.tca, head.dca, head.risk], [1.5, 0, 2]);
  const cross = detectObjects([0, -2, N, 0, 1], [["bot", "car", 2, 0, -1, 0]])[0];
  assert.ok(Math.abs(cross.tca - 2) < 1e-4 && cross.dca < 1e-4 && cross.risk === 2);
  const away = detectObjects([0, 0, 0, 0.5, 0], [["bot", "car", 2, 0, 1, 0]])[0];
  assert.deepEqual([away.tca, away.dca, away.risk], [0, 2, 0]);
  assert.deepEqual(nearestPoint({ shape: "box", center: [1, 0], half_extents: [0.5, 0.5], yaw: 0 }, -2, 0.2), [0.5, 0.2]);
  assert.deepEqual(nearestPoint({ shape: "cylinder", center: [0, 0], radius: 0.5 }, 2, 0), [0.5, 0]);
});
