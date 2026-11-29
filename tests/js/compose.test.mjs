import test from "node:test";
import assert from "node:assert/strict";
import { fakeContext } from "./fakectx.mjs";
import { THEME } from "../../src/synthax/server/static/js/theme.js";
import { TIERS } from "../../src/synthax/server/static/js/renderer.js";
import { LAYER } from "../../src/synthax/server/static/js/drawlist.js";
import { buildItems, cameraFor, drawDemo, egoOf } from "../../src/synthax/server/static/js/compose.js";
import { followTarget } from "../../src/synthax/server/static/js/camera.js";

export const SCENE = {
  name: "junction_40000_level1",
  bounds: { min: [-5, -5], max: [5, 5] },
  obstacles: [{ id: "sw", shape: "box", center: [-2.9, -2.9], half_extents: [2.1, 2.1], yaw: 0, height: 0.5, tag: "building" }],
  paths: [{ id: "lane_south_in", kind: "lane", width: 0.55, points: [[-0.275, -4.7], [-0.275, -0.8]] }],
  overlays: {
    route: [[-0.275, -4], [-0.275, -0.8], [-0.275, 4]], stop_line: [[-0.55, -0.8], [0, -0.8]],
    zone: [[-0.8, -0.8], [0.8, 0.8]], lanes: [], intent: "straight",
  },
};
export const FRAME = {
  step: 30, time: 1, driver_status: "approaching",
  vehicles: [
    { id: "ego", kind: "ego", pose: [-0.275, -3.2, Math.PI / 2], size: [0.25, 0.12], active: true },
    { id: "bot1", kind: "actor", pose: [0.275, -1.5, -Math.PI / 2], size: [0.25, 0.12], active: true },
  ],
  ego: { pose: [-0.275, -3.2, Math.PI / 2], speed: 0.8, yaw_rate: 0 },
  objects: [{ id: "bot1", kind: "car", position: [1.7, -0.55], velocity: [-1.5, 0], distance: 1.79, tca: 1.1, dca: 0.55, risk: 1 }],
  hud: { speed: 0.8, time: 1, intent: "straight", collided_with: null, success: false },
};
const follow = { ...followTarget(FRAME.ego.pose, 0.8, 0), vx: 0, vy: 0, vyaw: 0, ready: true };

test("a demo frame has every kind of item, sorted by layer", () => {
  const cam = cameraFor("chase", follow, 640, 360);
  const items = buildItems(cam, SCENE, FRAME, THEME, TIERS.high);
  const layers = items.map((i) => i.layer);
  assert.deepEqual(layers, [...layers].sort((a, b) => a - b));
  for (const fill of [THEME.scene.ground, THEME.scene.road, THEME.overlay.route, THEME.cars.ego.body, THEME.cars.actor.body]) {
    assert.ok(items.some((i) => i.fill === fill), fill);
  }
  assert.ok(items.some((i) => i.kind === "text" && i.text.startsWith("car ") && i.color === THEME.risk[1]));
  assert.ok(items.some((i) => i.shadow));
  assert.ok(!buildItems(cam, SCENE, FRAME, THEME, TIERS.low).some((i) => i.shadow), "no shadows on the low tier");
  assert.equal(egoOf(FRAME).id, "ego");
  assert.ok(items.filter((i) => i.layer === LAYER.LABEL).length >= 9);
});

test("drawing two viewports paints both and the HUD once", () => {
  const ctx = fakeContext();
  drawDemo(ctx, SCENE, FRAME, follow, [
    { x: 0, y: 0, width: 400, height: 360, camera: "chase", hud: true },
    { x: 400, y: 0, width: 240, height: 360, camera: "bird", hud: false },
  ], THEME, TIERS.high, 1.5);
  assert.equal(ctx.calls.filter((c) => c[0] === "clip").length, 2);
  const texts = ctx.calls.filter((c) => c[0] === "fillText").map((c) => c[1]);
  assert.equal(texts.filter((t) => t === "approaching").length, 1);
  assert.ok(ctx.calls.some((c) => c[0] === "scale" && c[1] === 1.5));
});
