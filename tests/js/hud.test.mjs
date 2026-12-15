import test from "node:test";
import assert from "node:assert/strict";
import { fakeContext } from "./fakectx.mjs";
import {
  formatSpeed, speedFraction, speedArc, formatTime, gapAhead, formatGap, intentArrow, bannerText, hudModel, drawHud, ARC_START, ARC_SWEEP,
} from "../../src/synthax/server/static/js/hud.js";

const THEME = { text: "t", muted: "m", accent: "a", track: "k", panel: "p", danger: "d", success: "s", bannerText: "b" };
const OBJECTS = [
  { id: "behind", kind: "car", position: [-0.5, 0], distance: 0.5 },
  { id: "far", kind: "car", position: [2.0, 0.3], distance: 2.02 },
  { id: "near", kind: "pedestrian", position: [1.0, -0.2], distance: 1.02 },
];

test("speed and its gauge", () => {
  assert.equal(formatSpeed(0.8437), "0.84");
  assert.equal(formatSpeed(-0.001), "0.00");
  assert.equal(formatSpeed(null), "-");
  assert.equal(speedFraction(0.75), 0.5);
  assert.equal(speedFraction(9), 1);
  assert.equal(speedFraction(undefined), 0);
  assert.deepEqual(speedArc(0), [ARC_START, ARC_START]);
  assert.deepEqual(speedArc(1), [ARC_START, ARC_START + ARC_SWEEP]);
  assert.deepEqual(speedArc(2), speedArc(1));
});

test("simulation time", () => {
  assert.equal(formatTime(0), "0.0 s");
  assert.equal(formatTime(12.34), "12.3 s");
  assert.equal(formatTime(65.21), "1:05.2");
  assert.equal(formatTime(130), "2:10.0");
  assert.equal(formatTime(null), "-");
});

test("the gap is to the nearest object ahead", () => {
  assert.equal(gapAhead(OBJECTS).id, "near");
  assert.equal(formatGap(OBJECTS), "gap 1.02 m (pedestrian)");
  assert.equal(formatGap([OBJECTS[0]]), "gap clear");
  assert.equal(formatGap(undefined), "gap clear");
});

test("intent arrows stay in the unit box and mirror left to right", () => {
  for (const intent of ["straight", "left", "right"]) {
    assert.ok(intentArrow(intent).every(([x, y]) => x >= 0 && x <= 1 && y >= 0 && y <= 1));
  }
  assert.deepEqual(intentArrow("right"), intentArrow("left").map(([x, y]) => [1 - x, y]));
  assert.ok(Math.min(...intentArrow("left").map((p) => p[0])) < 0.1, "the left arrow points left");
  assert.equal(intentArrow(null), null);
});

test("a collision banner outranks arrival", () => {
  assert.deepEqual(bannerText({ hud: { collided_with: "bot2", success: false } }), { text: "COLLISION with bot2", danger: true });
  assert.deepEqual(bannerText({ hud: { success: true } }), { text: "ARRIVED", danger: false });
  assert.equal(bannerText({ hud: {} }), null);
});

test("the model reads a live frame, and drawing paints every part", () => {
  const frame = {
    time: 3.2, driver_status: "approaching", objects: OBJECTS,
    hud: { speed: 0.9, time: 3.2, intent: "left", collided_with: "bot1" }, ego: { speed: 0.9 },
  };
  const m = hudModel(frame);
  assert.equal(m.speed, "0.90"); assert.equal(m.time, "3.2 s"); assert.equal(m.status, "approaching"); assert.equal(m.intent, "left");
  const ctx = fakeContext();
  drawHud(ctx, frame, 800, 450, THEME);
  const texts = ctx.calls.filter((c) => c[0] === "fillText").map((c) => c[1]);
  for (const t of ["0.90", "m/s", "approaching", "gap 1.02 m (pedestrian)", "3.2 s", "COLLISION with bot1"]) assert.ok(texts.includes(t), t);
  assert.ok(ctx.calls.filter((c) => c[0] === "arc").length >= 3);
  assert.equal(ctx.calls[ctx.calls.length - 1][0], "restore");
  const quiet = fakeContext();
  drawHud(quiet, { hud: { speed: 0 }, objects: [] }, 800, 450, THEME);
  assert.equal(quiet.calls.filter((c) => c[0] === "fillRect").length, 2, "the text and time plates only, no banner");
  assert.equal(ctx.calls.filter((c) => c[0] === "fillRect").length, 3);
});

test("an attempt that ends without arriving or crashing says time out", () => {
  assert.deepEqual(bannerText({ done: true, hud: {} }), { text: "TIME OUT", danger: true });
  assert.deepEqual(bannerText({ done: true, hud: { success: true } }), { text: "ARRIVED", danger: false });
  assert.equal(bannerText({ done: false, hud: {} }), null);
});

test("Keep trying's attempt and tally are drawn in their own plate, top right", () => {
  const tries = { attempt: "Attempt 3", tally: "1 arrived · 2 crashed · 0 timed out" };
  const frame = { hud: { speed: 0 }, objects: [], tries };
  assert.deepEqual(hudModel(frame).tries, tries);
  assert.equal(hudModel({ hud: {} }).tries, null);
  const ctx = fakeContext();
  drawHud(ctx, frame, 800, 450, THEME);
  const texts = ctx.calls.filter((c) => c[0] === "fillText").map((c) => c[1]);
  assert.ok(texts.includes("Attempt 3") && texts.includes(tries.tally));
  assert.equal(ctx.calls.filter((c) => c[0] === "fillRect").length, 3, "the text and time plates and the tries plate");
});
