import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { buildItems, cameraFor } from "../../src/synthax/server/static/js/compose.js";
import { followTarget, freeCamera, makeFree } from "../../src/synthax/server/static/js/camera.js";
import { THEME } from "../../src/synthax/server/static/js/theme.js";
import { TIERS } from "../../src/synthax/server/static/js/renderer.js";

// The junction demo scene at rush hour (level 3, six bots), as the server sends it.
const { scene, frame } = JSON.parse(readFileSync(new URL("junction_frame.json", import.meta.url), "utf8"));
const MEDIAN_MS = 8;
const ITEM_CAP = 1200;
const BUILDS = 200;

const ego = frame.vehicles.find((v) => v.kind === "ego");
const follow = { ...followTarget(ego.pose, 0.5, 0), vx: 0, vy: 0, vyaw: 0, ready: true };
const CAMERAS = {
  chase: cameraFor("chase", follow, 1920, 1080, ego.pose),
  cockpit: cameraFor("cockpit", follow, 1920, 1080, ego.pose),
  bird: cameraFor("bird", follow, 1920, 1080, ego.pose),
  free: freeCamera(makeFree(0, 0, 0.8), [0, 0], 1920, 1080),
};

for (const [name, cam] of Object.entries(CAMERAS)) {
  test(`the ${name} draw list of the junction builds in under ${MEDIAN_MS} ms (median of ${BUILDS}) with at most ${ITEM_CAP} items`, () => {
    const times = [];
    let count = 0;
    for (let i = 0; i < BUILDS; i++) {
      const t0 = performance.now();
      count = buildItems(cam, scene, frame, THEME, TIERS.high, 1.5).length;
      times.push(performance.now() - t0);
    }
    times.sort((a, b) => a - b);
    const median = times[BUILDS / 2];
    assert.ok(median < MEDIAN_MS, `median ${median.toFixed(2)} ms`);
    assert.ok(count > 100 && count <= ITEM_CAP, `${count} items`);
  });
}
