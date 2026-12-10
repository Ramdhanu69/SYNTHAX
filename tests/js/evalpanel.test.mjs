import test from "node:test";
import assert from "node:assert/strict";
import { fakeContext } from "./fakectx.mjs";
import {
  SERIES, pct, interval, formatP, formatComparison, jobRequest, progress, resultRows, barGeometry, chartHeight,
  drawTile, drawBars, LABEL, ROW,
} from "../../src/synthax/server/static/js/evalpanel.js";

const VIEW = {
  spec: { models: ["oracle", "npz:upload-1"] },
  progress: { done: 3, total: 8 },
  results: {
    oracle: { episodes: 2, success_rate: 1, success_ci: [0.342, 1], collision_rate: 0, timeout_rate: 0, error_rate: 0, mean_steps: 270.5, min_clearance: 0.41 },
    "npz:upload-1": { episodes: 1, success_rate: 0, success_ci: [0, 0.793], collision_rate: 1, timeout_rate: 0, error_rate: 0, mean_steps: 88, min_clearance: 0 },
  },
};

test("series differ in colour and in pattern", () => {
  assert.equal(new Set(SERIES.map((s) => s.color)).size, SERIES.length);
  assert.equal(new Set(SERIES.map((s) => s.pattern)).size, SERIES.length);
});

test("number formats", () => {
  assert.equal(pct(0.6667), "67%");
  assert.equal(pct(0.6667, 1), "66.7%");
  assert.equal(pct(null), "-");
  assert.equal(pct(NaN), "-");
  assert.equal(interval([0.342, 1]), "34% to 100%");
  assert.equal(interval(null), "-");
  assert.equal(formatP(0.0004), "p < 0.001");
  assert.equal(formatP(0.03125), "p = 0.031");
  assert.equal(formatP(undefined), "-");
});

test("comparisons read as points with the interval and p", () => {
  const c = { a: "oracle", b: "mine", seeds: 5, diff: 0.2, diff_ci: [-0.2, 0.6], p_b_better: 0.1875, only_a: 1, only_b: 2 };
  assert.equal(formatComparison(c), "mine vs oracle: +20 points (−20 to +60), one-sided p = 0.188 that mine succeeds more; 2 seeds only mine, 1 only oracle");
  assert.match(formatComparison({ ...c, diff: 0, diff_ci: [0, 0] }), /±0 points \(±0 to ±0\)/);
  assert.equal(formatComparison({ a: "x", b: "y", seeds: 0 }), "y vs x: no paired seeds yet");
});

test("the job request", () => {
  const base = { models: ["oracle", "zero"], scene: "junction", trafficLevel: "2", episodes: 20, seedStart: 1000, world: "R" };
  assert.deepEqual(jobRequest(base), { models: ["oracle", "zero"], scene: "junction", episodes: 20, seed_start: 1000, world: "R", traffic_level: 2 });
  assert.equal("traffic_level" in jobRequest({ ...base, trafficLevel: "mixed" }), false);
  assert.equal("traffic_level" in jobRequest({ ...base, scene: "file:corridor" }), false);
  assert.throws(() => jobRequest({ ...base, models: [] }), /1 to 4 models/);
  assert.throws(() => jobRequest({ ...base, models: ["a", "b", "c", "d", "e"] }), /1 to 4 models/);
  assert.throws(() => jobRequest({ ...base, episodes: 201 }), /episodes/);
  assert.throws(() => jobRequest({ ...base, episodes: 2.5 }), /episodes/);
  assert.throws(() => jobRequest({ ...base, seedStart: -1 }), /seed/);
  assert.throws(() => jobRequest({ ...base, seedStart: 2147483647 }), /seed/);
});

test("progress and result rows", () => {
  assert.equal(progress(VIEW), 0.375);
  assert.equal(progress({ progress: { done: 0, total: 0 } }), 0);
  const rows = resultRows(VIEW);
  assert.deepEqual(rows.map((r) => [r.model, r.i, r.n, r.rate]), [["oracle", 0, 2, 1], ["npz:upload-1", 1, 1, 0]]);
  assert.equal(rows[0].text, "100% success (34% to 100%), 0% collision, 0% timeout; 271 steps on average, min clearance 0.41 m; n = 2");
  const alone = resultRows({ ...VIEW, results: { oracle: { ...VIEW.results.oracle, min_clearance: null } } });
  assert.match(alone[0].text, /min clearance n\/a \(no other vehicles\); n = 2$/);
  const empty = resultRows({ ...VIEW, results: {} });
  assert.equal(empty[0].text, "no episodes yet");
  assert.equal(empty[0].rate, null);
});

test("bar geometry stays inside the plot", () => {
  assert.deepEqual(barGeometry(0.5, [0.25, 0.75], 100, 200), { x: 100, w: 100, lo: 150, hi: 250 });
  assert.deepEqual(barGeometry(1, [0.9, 1.2], 0, 100), { x: 0, w: 100, lo: 90, hi: 100 });
  assert.deepEqual(barGeometry(null, null, 10, 100), { x: 10, w: 0, lo: null, hi: null });
  assert.equal(barGeometry(-0.1, [-0.2, 0], 0, 100).w, 0);
  assert.equal(chartHeight([1, 2, 3]), 3 * ROW + 18);
});

test("tiles and bars draw what the geometry says", () => {
  for (const s of SERIES) {
    const ctx = fakeContext();
    drawTile(ctx, s);
    assert.ok(ctx.calls.some((c) => c[0] === "fillRect"), s.pattern);
  }
  const ctx = fakeContext();
  const rows = resultRows(VIEW);
  drawBars(ctx, rows, LABEL + 8 + 200, ["fill-a", "fill-b"]);
  const bars = ctx.calls.filter((c) => c[0] === "fillRect");
  assert.deepEqual(bars[0].slice(1), [LABEL, 4, 200, 23]);
  assert.deepEqual(bars[1].slice(1), [LABEL, ROW + 4, 0, 23]);
  assert.ok(ctx.calls.some((c) => c[0] === "set" && c[1] === "fillStyle" && c[2] === "fill-b"));
  const whisker = ctx.calls.filter((c) => c[0] === "moveTo")[0];
  assert.deepEqual(whisker.slice(1), [LABEL + 0.342 * 200, 15]);
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === "100%"));
});
