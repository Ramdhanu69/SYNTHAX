import test from "node:test";
import assert from "node:assert/strict";
import { fakeContext } from "./fakectx.mjs";
import {
  DPR_CAP, TIERS, pixelRatio, fitCanvas, makeMonitor, drawItems, renderView,
} from "../../src/synthax/server/static/js/renderer.js";

const POLY = { kind: "poly", pts: [[0, 0], [10, 0], [10, 10]], fill: "#111", glow: "#0ff" };
const SHADOW = { kind: "poly", pts: [[0, 0], [1, 0], [1, 1]], fill: "#000", shadow: true };
const LINE = { kind: "line", pts: [[0, 0], [5, 5]], stroke: "#fff", width: 2, dash: [4, 4] };
const TEXT = { kind: "text", x: 50, y: 20, text: "car 1.0 m", color: "#fff", size: 12, align: "center", background: "#000" };

test("the pixel ratio is capped at 1.5, and at 1 on the low tier", () => {
  assert.equal(DPR_CAP, 1.5);
  assert.equal(pixelRatio({ devicePixelRatio: 3 }), 1.5);
  assert.equal(pixelRatio({ devicePixelRatio: 1.25 }), 1.25);
  assert.equal(pixelRatio({}), 1);
  assert.equal(pixelRatio({ devicePixelRatio: 2 }, TIERS.low), 1);
});

test("fitting the canvas sets its backing size once", () => {
  const canvas = { clientWidth: 400, clientHeight: 300, width: 0, height: 0 };
  assert.equal(fitCanvas(canvas, 1.5), true);
  assert.deepEqual([canvas.width, canvas.height], [600, 450]);
  assert.equal(fitCanvas(canvas, 1.5), false);
});

test("the monitor drops to the low tier above 25 ms and recovers slowly", () => {
  const m = makeMonitor();
  for (let i = 0; i < 20; i++) assert.equal(m.sample(10), TIERS.high);
  let frames = 0;
  while (m.sample(40) === TIERS.high) frames++;
  assert.ok(frames > 0 && frames < 30, "a few slow frames are smoothed over, then it drops");
  assert.equal(m.sample(10), TIERS.low, "one fast frame does not bring it back");
  let back = 0;
  while (m.sample(8) === TIERS.low) back++;
  assert.ok(back >= 80, `recovered after ${back} frames`);
  const once = makeMonitor();
  once.sample(10);
  assert.equal(once.sample(60), TIERS.high, "a single spike is smoothed");
});

test("the high tier draws glow and shadows; the low tier skips both", () => {
  const hi = fakeContext();
  drawItems(hi, [SHADOW, POLY], TIERS.high);
  assert.equal(hi.calls.filter((c) => c[0] === "fill").length, 2);
  assert.ok(hi.calls.some((c) => c[0] === "set" && c[1] === "shadowBlur" && c[2] > 0));
  assert.ok(hi.calls.some((c) => c[0] === "set" && c[1] === "shadowColor" && c[2] === "#0ff"));
  const lo = fakeContext();
  drawItems(lo, [SHADOW, POLY], TIERS.low);
  assert.equal(lo.calls.filter((c) => c[0] === "fill").length, 1);
  assert.ok(!lo.calls.some((c) => c[0] === "set" && c[1] === "shadowBlur" && c[2] > 0));
  assert.equal(lo.props.shadowBlur, 0);
});

test("polygons, dashed lines and plated text become canvas calls", () => {
  const ctx = fakeContext();
  drawItems(ctx, [POLY, LINE, TEXT], TIERS.low);
  const names = ctx.calls.filter((c) => c[0] !== "set").map((c) => c[0]);
  assert.deepEqual(names.slice(0, 6), ["beginPath", "moveTo", "lineTo", "lineTo", "closePath", "fill"]);
  assert.ok(ctx.calls.some((c) => c[0] === "setLineDash" && c[1].length === 2));
  assert.ok(ctx.calls.some((c) => c[0] === "stroke"));
  const plate = ctx.calls.find((c) => c[0] === "fillRect");
  assert.ok(plate && plate[3] > 6 * TEXT.text.length);
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === TEXT.text));
  assert.equal(ctx.props.globalAlpha, 1);
});

test("a view clips to its rectangle and paints sky over ground", () => {
  const ctx = fakeContext();
  renderView(ctx, { x: 10, y: 0, width: 100, height: 80, horizon: 30, sky: "sky", ground: "ground" }, [POLY], TIERS.high);
  const names = ctx.calls.map((c) => (c[0] === "set" ? "set:" + c[1] : c[0]));
  assert.equal(names[0], "save");
  assert.ok(names.includes("clip") && names.includes("translate"));
  const rects = ctx.calls.filter((c) => c[0] === "fillRect");
  assert.deepEqual(rects[0].slice(1), [0, 0, 100, 80]);
  assert.deepEqual(rects[1].slice(1), [0, 0, 100, 30]);
  assert.equal(names[names.length - 1], "restore");
});
