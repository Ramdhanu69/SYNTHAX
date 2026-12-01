import test from "node:test";
import assert from "node:assert/strict";
import {
  badge, modelLabel, driverName, modelOfDriver, uploadProblem, uploadUrl, drivable, MAX_UPLOAD,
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
