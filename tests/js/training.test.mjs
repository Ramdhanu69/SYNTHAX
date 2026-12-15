import test from "node:test";
import assert from "node:assert/strict";
import {
  CURVE, DURATIONS, MEASURED_SPEED, curveContrast, curveGeometry, drawCurve, estimateMinutes, formatDuration, formatSpeed,
  formatSteps, pctText, runState, stackLabels, stageLine, trainRequest, watchDriver,
} from "../../src/synthax/server/static/js/training.js";
import { simulateCvd } from "../../src/synthax/server/static/js/theme.js";
import { fakeContext } from "./fakectx.mjs";

const PROGRESS = {
  run: "app-narrow-gap-20261206-120000", running: true, total_steps: 800000, step: 409600, wall_seconds: 300,
  stage: "b", stage_number: 2, stage_count: 6, stage_text: "Learning to reach the goal on an empty road", stage_success: 0.62,
  steps_per_second: 1400, eta_seconds: 279,
  series: [{ step: 4096, success: null }, { step: 200000, success: 0.5 }, { step: 409600, success: 0.25 }],
  stage_changes: [{ step: 4096, stage: "a" }, { step: 200000, stage: "b" }],
};

test("the durations are estimates from the measured speed", () => {
  assert.deepEqual(DURATIONS.map((d) => d.title), ["Quick try", "Proper", "Long"]);
  const minutes = DURATIONS.map((d) => estimateMinutes(d.steps));
  assert.ok(minutes[0] >= 8 && minutes[0] <= 12, `quick ${minutes[0]}`);
  assert.ok(minutes[1] >= 35 && minutes[1] <= 45, `proper ${minutes[1]}`);
  assert.ok(minutes[2] >= 120 && minutes[2] <= 240, `long ${minutes[2]}`);
  assert.ok(DURATIONS.every((d) => d.steps >= 10_000 && d.steps <= 20_000_000), "within the server's caps");
  assert.equal(MEASURED_SPEED, 1440);
});

test("the request names the saved map or the junction and the steps", () => {
  assert.deepEqual(trainRequest({ map: "narrow-gap-714a20d3.json" }, "proper"), { map: "narrow-gap-714a20d3.json", total_timesteps: 3_500_000 });
  assert.deepEqual(trainRequest({ junction: true }, "quick"), { junction: true, total_timesteps: 800_000 });
  assert.deepEqual(trainRequest({ junction: true }, "nonsense"), { junction: true, total_timesteps: 800_000 });
});

test("times, steps and speeds read plainly", () => {
  assert.equal(formatDuration(null), "-");
  assert.equal(formatDuration(Infinity), "-");
  assert.equal(formatDuration(-3), "0 s");
  assert.equal(formatDuration(42.4), "42 s");
  assert.equal(formatDuration(600), "10 min");
  assert.equal(formatDuration(3600 + 5 * 60), "1 h 05 min");
  assert.equal(formatSteps(1234567), "1,234,567");
  assert.equal(formatSpeed(1440.4), "1,440 steps a second");
  assert.equal(formatSpeed(null), "measuring");
  assert.equal(pctText(0.625), "63%");
  assert.equal(pctText(null), "-");
});

test("the stage line says where the run is", () => {
  assert.equal(stageLine(PROGRESS), "Stage 2 of 6: Learning to reach the goal on an empty road · 62% of its recent tries at this stage reach the goal");
  assert.equal(stageLine({ ...PROGRESS, stage_success: null }), "Stage 2 of 6: Learning to reach the goal on an empty road");
  assert.match(stageLine({ run: "x", running: true, series: [] }), /^Starting up/);
  assert.match(stageLine({ run: null }), /^No training yet/);
  assert.match(stageLine(null), /^No training yet/);
});

test("the run state", () => {
  assert.equal(runState({ run: "r", running: true, stopping: false, map_name: "Narrow gap" }), "Training on Narrow gap");
  assert.match(runState({ run: "r", running: true, stopping: true }), /^Stopping/);
  assert.equal(runState({ run: "r", running: false, returncode: 0 }), "Finished");
  assert.match(runState({ run: "r", running: false, returncode: 1 }), /code 1/);
  assert.equal(runState({ run: null }), "");
});

test("curve geometry spans the run, skips empty points and marks stage changes", () => {
  const pad = { left: 40, right: 10, top: 10, bottom: 30 };
  const g = curveGeometry(PROGRESS, 450, 240, pad);
  assert.equal(g.xMax, 800000);
  assert.deepEqual(g.points, [[40 + 0.25 * 400, 210 - 0.5 * 200], [40 + 0.512 * 400, 210 - 0.25 * 200]]);
  assert.deepEqual(g.markers, [{ x: 140, label: "b", row: 0 }]);
  assert.deepEqual(g.grid.map((l) => [l.y, l.label]), [[210, "0%"], [110, "50%"], [10, "100%"]]);
  const over = curveGeometry({ ...PROGRESS, total_steps: 100000 }, 450, 240, pad);
  assert.equal(over.xMax, 409600, "a run past its total stretches the axis");
  const empty = curveGeometry(null, 450, 240, pad);
  assert.deepEqual([empty.points, empty.markers, empty.xMax], [[], [], 1]);
});

test("drawing paints the background, dashed markers and the line", () => {
  const ctx = fakeContext();
  drawCurve(ctx, curveGeometry(PROGRESS, 450, 240), 450, 240);
  const names = ctx.calls.map((c) => c[0]);
  assert.deepEqual(ctx.calls[1], ["fillRect", 0, 0, 450, 240]);
  assert.ok(ctx.calls.some((c) => c[0] === "setLineDash" && c[1].length === 2));
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === "stage b"));
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === "800,000 steps"));
  assert.equal(names.filter((n) => n === "lineTo").length, 3 + 1 + 1, "three grid lines, one marker, one curve segment");
});

test("curve colours are readable and stay apart for colour-blind viewers", () => {
  const c = curveContrast();
  assert.ok(c.text >= 4.5, `text ${c.text}`);
  assert.ok(c.line >= 3 && c.marker >= 3, `line ${c.line}, marker ${c.marker}`);
  for (const type of ["protanopia", "deuteranopia"]) {
    const [a, b] = [simulateCvd(CURVE.line, type), simulateCvd(CURVE.marker, type)];
    const distance = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    assert.ok(distance > 0.3, `${type}: ${distance}`);
  }
});

test("stage labels promoted close together move to the next row instead of printing over each other", () => {
  const rows = stackLabels([{ x: 100, label: "b" }, { x: 120, label: "c1" }, { x: 140, label: "c2" }, { x: 300, label: "c3" }]);
  assert.deepEqual(rows.map((m) => m.row), [0, 1, 2, 0]);
  assert.deepEqual(stackLabels([]), []);
});

test("Watch it now follows the run while it trains, else plays its last milestone", () => {
  const milestones = [{ model: "run:r/00_untrained" }, { model: "run:r/01_final" }];
  assert.equal(watchDriver({ run: "app-x", latest: "run:app-x/latest", milestones }), "model:run:app-x");
  assert.equal(watchDriver({ run: "app-x", latest: null, milestones }), "model:run:r/01_final");
  assert.equal(watchDriver({ run: "app-x", latest: null, milestones: [] }), null);
});
