import test from "node:test";
import assert from "node:assert/strict";
import {
  browsable, failedEpisodes, failureCounts, episodeLabel, episodeUrl,
} from "../../src/synthax/server/static/js/episodes.js";

const row = (seed, outcome, extra = {}) => ({ seed, outcome, steps: 100 + seed, collided_with: null, error: null, ...extra });
const VIEW = {
  id: "0123456789abcdef",
  status: "done",
  spec: { models: ["oracle", "npz:upload-1"] },
  episodes: {
    oracle: [row(3, "success"), row(1, "timeout")],
    "npz:upload-1": [row(2, "collision", { collided_with: "bot_2" }), row(1, "error", { error: "boom" }), row(3, "success"), row(0, "timeout")],
  },
};

test("only finished jobs are browsed", () => {
  assert.equal(browsable(VIEW), true);
  assert.equal(browsable({ ...VIEW, status: "cancelled" }), true);
  assert.equal(browsable({ ...VIEW, status: "running" }), false);
  assert.equal(browsable(null), false);
});

test("failed episodes in model order, then by seed", () => {
  const all = failedEpisodes(VIEW);
  assert.deepEqual(all.map((e) => [e.model, e.seed, e.outcome]), [
    ["oracle", 1, "timeout"], ["npz:upload-1", 0, "timeout"], ["npz:upload-1", 1, "error"], ["npz:upload-1", 2, "collision"],
  ]);
  assert.equal(all[2].detail, "boom");
  assert.equal(all[3].detail, "bot_2");
});

test("filters by model and by outcome", () => {
  assert.deepEqual(failedEpisodes(VIEW, { model: "oracle" }).map((e) => e.seed), [1]);
  assert.deepEqual(failedEpisodes(VIEW, { outcome: "timeout" }).map((e) => e.model), ["oracle", "npz:upload-1"]);
  assert.deepEqual(failedEpisodes(VIEW, { model: "npz:upload-1", outcome: "collision" }).map((e) => e.seed), [2]);
  assert.deepEqual(failedEpisodes(VIEW, { model: "oracle", outcome: "collision" }), []);
  assert.deepEqual(failedEpisodes({ ...VIEW, episodes: {} }), []);
});

test("counts, labels and the replay request", () => {
  assert.deepEqual(failureCounts(VIEW), { oracle: { collision: 0, timeout: 1, error: 0 }, "npz:upload-1": { collision: 1, timeout: 1, error: 1 } });
  assert.equal(episodeLabel(failedEpisodes(VIEW)[3]), "npz:upload-1 · seed 2 · collision (bot_2) · 102 steps");
  assert.equal(episodeLabel(failedEpisodes(VIEW)[0]), "oracle · seed 1 · timeout · 101 steps");
  assert.equal(episodeUrl(VIEW.id, "npz:upload-1", 2), "/api/eval/0123456789abcdef/episode?model=npz%3Aupload-1&seed=2");
});
