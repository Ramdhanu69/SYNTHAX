import test from "node:test";
import assert from "node:assert/strict";
import {
  badge, cleanName, compareOptions, modelLabel, driverName, modelOfDriver, uploadProblem, uploadUrl, drivable, MAX_UPLOAD,
} from "../../src/synthax/server/static/js/models.js";

const FIT = { id: "npz:upload-1", kind: "npz", name: "car A", activation: "tanh", layers: [64, 64, 2], compatible: true, reason: null };
const MISFIT = { id: "npz:old", kind: "npz", name: "old", activation: "relu", layers: [8, 2], compatible: false, reason: "it observes 23 values" };
const BROKEN = { id: "npz:broken", kind: "npz", error: "file: wrong magic bytes" };
const ORACLE = { id: "oracle", kind: "builtin", name: "oracle", compatible: true };

test("badges say whether a model fits", () => {
  assert.deepEqual(badge(FIT), { text: "fits", kind: "ok", title: "fits this scene" });
  assert.deepEqual(badge(MISFIT), { text: "does not fit", kind: "bad", title: "it observes 23 values" });
  assert.equal(badge(BROKEN).text, "invalid");
  assert.equal(badge(BROKEN).title, "file: wrong magic bytes");
  assert.equal(badge({ id: "x" }).kind, "unknown");
});

test("labels and driver names", () => {
  assert.equal(modelLabel(FIT), "car A (tanh 64-64-2)");
  assert.equal(modelLabel(ORACLE), "oracle (built-in)");
  assert.equal(modelLabel({ id: "policy-file", kind: "policy-file", name: "mine.py" }), "mine.py");
  assert.equal(modelLabel(BROKEN), "npz:broken");
  assert.equal(driverName("npz:upload-1"), "model:npz:upload-1");
  assert.equal(modelOfDriver("model:npz:upload-1"), "npz:upload-1");
  assert.equal(modelOfDriver("oracle"), null);
  assert.equal(modelOfDriver(undefined), null);
});

test("a goal model's name does not say goal twice", () => {
  const goal = { id: "npz:goal_gap_s0", kind: "npz", name: "goal goal_gap_s0", activation: "tanh", layers: [64, 64, 2] };
  assert.equal(modelLabel(goal), "goal_gap_s0 (tanh 64-64-2)");
  assert.equal(cleanName("goal goal_junction_s0"), "goal_junction_s0");
  assert.equal(cleanName("goal goal-gap"), "goal-gap");
  assert.equal(cleanName("goal app-narrow-gap-20261206-120000 final"), "goal app-narrow-gap-20261206-120000 final");
  assert.equal(cleanName("goal gap"), "goal gap"); // a different second word stays
  assert.equal(cleanName("car A"), "car A");
  assert.equal(cleanName("goal goal"), "goal goal");
});

test("upload checks mirror the server's", () => {
  assert.equal(uploadProblem("car A (1).npz", 1000), null);
  assert.equal(uploadProblem("CAR.NPZ", 1000), null);
  assert.match(uploadProblem("model.zip", 1000), /\.npz/);
  assert.match(uploadProblem("a/b.npz", 1000), /rename/);
  assert.match(uploadProblem("big.npz", MAX_UPLOAD + 1), /at most 20 MB/);
  assert.match(uploadProblem("empty.npz", 0), /empty/);
  assert.equal(uploadUrl("car A (1).npz"), "/api/models/upload?filename=car%20A%20(1).npz");
});

test("only fitting or unknown models drive", () => {
  assert.deepEqual(drivable([FIT, MISFIT, BROKEN, ORACLE, { id: "u" }]).map((m) => m.id), ["npz:upload-1", "oracle", "u"]);
});

test("the compare selects list the drivable models and always show the two models compared", () => {
  const plain = compareOptions([FIT, MISFIT, ORACLE]);
  assert.deepEqual(plain.a.options.map((o) => o.value), ["npz:upload-1", "oracle"]);
  assert.equal(plain.a.selected, null);
  // A journey pair: milestone models the list may not hold, worded by the journey's labels.
  const picks = { a: "run:r1/00_untrained", b: "run:r1/final" };
  const labels = { a: "Untrained", b: "Final" };
  const pair = compareOptions([FIT, ORACLE], picks, labels);
  assert.equal(pair.a.selected, "run:r1/00_untrained");
  assert.equal(pair.b.selected, "run:r1/final");
  assert.deepEqual(pair.a.options.find((o) => o.value === picks.a), { value: picks.a, text: "Untrained" });
  assert.deepEqual(pair.b.options.find((o) => o.value === picks.b), { value: picks.b, text: "Final" });
  assert.equal(pair.a.options.some((o) => o.value === picks.b), false); // each select lists only its own pick
  // A pick the list already holds keeps its place and takes the journey's wording.
  const known = compareOptions([FIT, ORACLE], { a: "oracle", b: "npz:upload-1" }, { a: "Expert" });
  assert.deepEqual(known.a.options.map((o) => o.text), ["car A (tanh 64-64-2)", "Expert"]);
  assert.deepEqual(known.b.options.map((o) => o.text), ["car A (tanh 64-64-2)", "oracle (built-in)"]);
  assert.equal(known.b.selected, "npz:upload-1");
  assert.equal(compareOptions([FIT], { a: "x" }).a.options.at(-1).text, "x"); // no label: the id
});
