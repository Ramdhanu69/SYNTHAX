import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  REPORT_EPISODES, compareDetail, expertOf, journeyPairs, journeyReduce, makeJourney, milestoneCaption, milestoneHeading, milestoneTitle, pairCaption,
  reportNames, reportModel, reportRequest,
} from "../../src/synthax/server/static/js/journey.js";

const RUN = "app-narrow-gap-20261206-120000";
const M = [
  { label: "untrained", step: 0, stage: "a", stage_success: null, model: `run:${RUN}/00_untrained` },
  { label: "stage_b", step: 120000, stage: "a", stage_success: 0.72, model: `run:${RUN}/01_stage_b` },
  { label: "stage_c1", step: 300000, stage: "b", stage_success: 0.7, model: `run:${RUN}/02_stage_c1` },
  { label: "final", step: 800000, stage: "c1", stage_success: 0.41, model: `run:${RUN}/03_final` },
];
const INFO = { run: RUN, kind: "custom", map: "narrow-gap-714a20d3.json", scene: "upload:0123456789abcdef", params: null, seed: 50000, milestones: M };

test("titles and captions in plain words", () => {
  assert.deepEqual(M.map(milestoneTitle), ["Untrained", "Ready for stage b", "Ready for stage c1", "Final"]);
  assert.match(milestoneCaption(M[0]), /never driven/);
  assert.equal(milestoneCaption(M[1]), "After 120,000 steps it passed stage a (72% of its last tries reached the goal) and moved on to stage b.");
  assert.equal(milestoneCaption(M[3]), "At the end, after 800,000 steps, at stage c1: 41% of its recent tries reached the goal.");
  assert.equal(milestoneCaption({ ...M[3], stage_success: null }), "At the end, after 800,000 steps, at stage c1.");
});

test("a milestone's heading drops the success rate when it has none", () => {
  assert.deepEqual(M.map(milestoneHeading), [
    "Untrained · 0 steps", "Ready for stage b · 120,000 steps · 72%", "Ready for stage c1 · 300,000 steps · 70%", "Final · 800,000 steps · 41%",
  ]);
  assert.equal(milestoneHeading({ ...M[3], stage_success: undefined }), "Final · 800,000 steps");
  assert.equal(milestoneHeading({ ...M[3], stage_success: 0 }), "Final · 800,000 steps · 0%");
});

test("milestones play two at a time, one pair after another", () => {
  assert.deepEqual(journeyPairs(M).map((p) => [p.a.label, p.b.label]), [["untrained", "stage_b"], ["stage_b", "stage_c1"], ["stage_c1", "final"]]);
  let s = makeJourney(M);
  assert.equal(s.phase, "ready");
  let out = journeyReduce(s, { type: "start" });
  assert.deepEqual([out.state.phase, out.state.index, out.show.b.label], ["playing", 0, "stage_b"]);
  s = out.state;
  assert.equal(journeyReduce(s, { type: "next", now: 0 }).state.index, 1, "next skips ahead while playing");
  out = journeyReduce(s, { type: "done" });
  assert.deepEqual([out.state.phase, out.show], ["between", null]);
  assert.equal(journeyReduce(out.state, { type: "done" }).state.phase, "between", "done only counts while playing");
  out = journeyReduce(out.state, { type: "next" });
  assert.deepEqual([out.state.phase, out.state.index, out.show.a.label], ["playing", 1, "stage_b"]);
  out = journeyReduce(journeyReduce(out.state, { type: "done" }).state, { type: "next" });
  assert.equal(out.state.index, 2);
  out = journeyReduce(out.state, { type: "done" });
  assert.deepEqual([out.state.phase, out.show], ["finished", null]);
  assert.equal(journeyReduce(out.state, { type: "next" }).show, null, "nothing after the last pair");
  out = journeyReduce(out.state, { type: "stop" });
  assert.deepEqual([out.state.phase, out.state.index], ["ready", 0]);
});

test("one milestone is not a journey", () => {
  const s = makeJourney(M.slice(0, 1));
  assert.equal(s.phase, "empty");
  assert.deepEqual(journeyReduce(s, { type: "start" }), { state: s, show: null });
  assert.equal(makeJourney([]).phase, "empty");
});

test("the compare request carries the pair's models, labels and caption on the run's scene and seed", () => {
  const s = journeyReduce(makeJourney(M), { type: "start" }).state;
  const d = compareDetail(INFO, s);
  assert.deepEqual(d.models, { a: M[0].model, b: M[1].model });
  assert.deepEqual(d.labels, { a: "Untrained", b: "Ready for stage b" });
  assert.deepEqual([d.scene, d.seed, d.traffic], [INFO.scene, 50000, null]);
  assert.match(d.caption, /^Part 1 of 3, same road and seed\. Left: Untrained\. Right: Ready for stage b\. After 120,000 steps/);
  assert.equal(pairCaption(s), d.caption);
  const junction = compareDetail({ ...INFO, scene: "junction", params: { seed: 50000, traffic_level: 1 } }, s);
  assert.equal(junction.traffic, 1);
});

test("the report card grades the final model against random, do-nothing and the expert", () => {
  assert.equal(reportModel(INFO), M[3].model);
  assert.equal(reportModel({ milestones: M.slice(0, 2) }), M[1].model);
  assert.equal(reportModel({ milestones: [] }), null);
  assert.deepEqual(reportRequest(INFO), {
    models: [M[3].model, "random", "zero", "path"], map: INFO.map, episodes: REPORT_EPISODES, seed_start: 50000 });
  const junction = { ...INFO, kind: "junction", map: null };
  assert.deepEqual(reportRequest(junction), {
    models: [M[3].model, "random", "zero", "oracle"], scene: "junction", episodes: 50, seed_start: 50000 });
  assert.equal(expertOf(junction), "oracle");
  assert.equal(reportNames(INFO)[M[3].model], "Your trained bot");
});

test("the report card explains in plain words when other work is running", async () => {
  const { REPORT_BUSY } = await import("../../src/synthax/server/static/js/trainview.js");
  assert.match(REPORT_BUSY, /^The report card can run when nothing else is running/);
  const view = readFileSync(new URL("../../src/synthax/server/static/js/trainview.js", import.meta.url), "utf8");
  assert.match(view, /e\.message\.startsWith\("busy:"\) \? REPORT_BUSY/);
  assert.match(view, /!s\.running && \$\("train-info"\)\.textContent === STOPPING\) info\(""\)/);
});
