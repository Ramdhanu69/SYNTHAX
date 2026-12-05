import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fakeContext } from "./fakectx.mjs";
import { AMBIENT, DIFFUSE, SUN, applyFog, fogAmount, fogColor, lightFactor, mix, shade } from "../../src/synthax/server/static/js/look.js";
import { LAYER, KERB, boxFootprint, buildingParts, kerbLines, prism, sceneItems, windowItems } from "../../src/synthax/server/static/js/drawlist.js";
import { carItems } from "../../src/synthax/server/static/js/vehicles.js";
import { makeCamera } from "../../src/synthax/server/static/js/projection.js";
import { TIERS, drawItems, renderView } from "../../src/synthax/server/static/js/renderer.js";
import { buildItems, cameraFor } from "../../src/synthax/server/static/js/compose.js";
import { followTarget } from "../../src/synthax/server/static/js/camera.js";
import { THEME, luminance } from "../../src/synthax/server/static/js/theme.js";

const { scene: JUNCTION, frame: FRAME } = JSON.parse(readFileSync(new URL("junction_frame.json", import.meta.url), "utf8"));
const FOG = { color: "#304060", near: 3, far: 11, max: 0.8 };

test("lighting: a roof keeps its colour, faces toward the sun are brighter than faces away", () => {
  assert.ok(Math.abs(lightFactor(0, 0, 1) - 1) < 1e-12);
  const toSun = lightFactor(SUN[0], SUN[1], 0), away = lightFactor(-SUN[0], -SUN[1], 0);
  assert.ok(toSun > away);
  assert.ok(Math.abs(away - AMBIENT / (AMBIENT + DIFFUSE * SUN[2])) < 1e-12, "turned away is ambient only");
  assert.equal(shade("#808080", 1), "#808080");
  assert.equal(shade("#808080", 0.5), "#404040");
  assert.equal(shade("#c0c0c0", 2), "#ffffff", "clamped to white");
  assert.equal(lightFactor(0, 0, 5), lightFactor(0, 0, 1), "normals need not be unit length");
});

test("fog: clear up close, blending to the horizon colour with depth, capped", () => {
  assert.equal(fogAmount(1, FOG), 0);
  assert.equal(fogAmount(3, FOG), 0);
  assert.ok(Math.abs(fogAmount(7, FOG) - 0.4) < 1e-12);
  assert.equal(fogAmount(50, FOG), 0.8);
  assert.equal(fogColor("#ffffff", 2, FOG), "#ffffff");
  const far = fogColor("#ffffff", 50, FOG), mid = fogColor("#ffffff", 7, FOG);
  assert.ok(luminance(far) < luminance(mid) && luminance(mid) < 1, "white sinks into the dark fog with depth");
  assert.equal(mix("#000000", "#ffffff", 0.5), "#808080");
  const items = [
    { layer: LAYER.SOLID, depth: 9, fill: "#ffffff", edge: "#000000" },
    { layer: LAYER.LABEL, depth: 9, fill: "#ffffff" },
    { layer: LAYER.SOLID, depth: 1, fill: "#ffffff" },
    { layer: LAYER.SOLID, depth: 9, fill: "rgba(0,0,0,0.4)" },
  ];
  applyFog(items, FOG, [LAYER.SOLID]);
  assert.notEqual(items[0].fill, "#ffffff");
  assert.deepEqual(items.slice(1).map((i) => i.fill), ["#ffffff", "#ffffff", "rgba(0,0,0,0.4)"]);
});

test("lit prisms shade each side from the sun and keep the roof colour; tapered tops narrow", () => {
  const cam = makeCamera({ x: -3, y: -3, z: 2, yaw: Math.PI / 4, pitch: 0.4 });
  const faces = prism(cam, boxFootprint(0, 0, 0.5, 0.5), 0, 0.4, { color: "#8090a0", edge: "#000000" });
  assert.equal(faces.length, 3, "two sides and the roof");
  assert.equal(faces[2].fill, "#8090a0");
  assert.notEqual(faces[0].fill, faces[1].fill, "the south and west faces get different light");
  assert.ok(faces.every((f) => f.edge === "#000000"));
  const narrow = prism(cam, boxFootprint(0, 0, 0.5, 0.5), 0, 0.4, { color: "#8090a0" }, 0, undefined, boxFootprint(0, 0, 0.3, 0.3));
  const span = (f) => Math.max(...f.pts.map((p) => p[0])) - Math.min(...f.pts.map((p) => p[0]));
  assert.ok(span(narrow[2]) < span(faces[2]));
});

test("kerbs run along the outer road edges only, and buildings stay the same for the same block", () => {
  const lanes = JUNCTION.paths.filter((p) => p.kind === "lane");
  const kerbs = kerbLines(lanes);
  assert.equal(kerbs.length, 8, "one outer edge per lane");
  for (const [a, b] of kerbs) {
    const off = Math.min(Math.abs(a[0]), Math.abs(a[1]));
    assert.ok(Math.abs(off - (0.55 + KERB.width / 2)) < 1e-9, `kerb at ${off}`);
    assert.ok(Math.hypot(b[0] - a[0], b[1] - a[1]) > 3);
  }
  const block = JUNCTION.obstacles.find((o) => o.tag === "building");
  const parts = buildingParts(block);
  assert.equal(parts.length, 4);
  assert.deepEqual(buildingParts(block), parts);
  assert.ok(new Set(parts.map((p) => p.height.toFixed(3))).size > 1, "heights vary");
  for (const p of parts) {
    assert.ok(p.height >= 0.26 && p.height <= 0.5);
    for (const [x, y] of p.footprint) {
      assert.ok(Math.abs(x - block.center[0]) <= 2.1 + 1e-9 && Math.abs(y - block.center[1]) <= 2.1 + 1e-9, "inside the block");
    }
  }
});

test("window rows sit on the camera's side of a building, as one multi-polygon per side", () => {
  const cam = makeCamera({ x: 0, y: -3, z: 0.6, yaw: Math.PI / 2, pitch: 0.2 });
  const items = windowItems(cam, boxFootprint(0, 0, 1, 0.5), 0.45, "#f2cf7a", 3);
  assert.equal(items.length, 1, "only the south face is seen");
  assert.equal(items[0].kind, "polys");
  assert.ok(items[0].polys.length >= 6 && items[0].polys.every((p) => p.length === 4));
  assert.ok(items[0].order >= 0.4 && items[0].order < 0.5, "after the walls, before the roof");
  assert.deepEqual(windowItems(makeCamera({ x: 0, y: -30, z: 0.6, yaw: Math.PI / 2 }), boxFootprint(0, 0, 1, 0.5), 0.45, "#fff", 3), [], "far away: no windows");
  const ctx = fakeContext();
  drawItems(ctx, items, TIERS.high);
  assert.equal(ctx.calls.filter((c) => c[0] === "fill").length, 1, "one fill for the whole row set");
  assert.equal(ctx.calls.filter((c) => c[0] === "closePath").length, items[0].polys.length);
});

test("a car: soft shadow, four wheels, body, glowing lamps on the seen end and a tapered cabin", () => {
  const cam = makeCamera({ x: 0, y: -1.3, z: 0.6, yaw: Math.PI / 2, pitch: 0.36 });
  const style = THEME.cars.actor;
  const items = carItems(cam, [0, 0, Math.PI / 2], [0.25, 0.12], style);
  const shadows = items.filter((i) => i.shadow);
  assert.deepEqual(shadows.map((s) => s.fill), [style.shadowSoft, style.shadow]);
  assert.ok(shadows.every((s) => s.layer === LAYER.MARKING));
  const solids = items.filter((i) => i.layer === LAYER.SOLID);
  assert.ok(solids.every((i) => i.depth === solids[0].depth), "one depth for the whole car");
  const wheels = solids.filter((i) => i.order < 0 && i.fill !== style.body);
  assert.ok(wheels.length >= 4, "wheels, drawn before the body");
  const lamps = items.filter((i) => i.glow);
  assert.ok(lamps.length >= 2 && lamps.every((l) => l.fill === style.taillight), "seen from behind: tail lamps");
  const ahead = carItems(cam, [0, 0, -Math.PI / 2], [0.25, 0.12], style).filter((i) => i.glow);
  assert.ok(ahead.length >= 2 && ahead.every((l) => l.fill === style.headlight), "seen from the front: headlamps");
  assert.ok(solids.some((i) => i.fill === style.body) && solids.some((i) => i.fill === style.cabin));
});

test("the junction frame's draw list has every part of the new look", () => {
  const ego = FRAME.vehicles.find((v) => v.kind === "ego");
  const follow = { ...followTarget(ego.pose, 0.5, 0), vx: 0, vy: 0, vyaw: 0, ready: true };
  const cam = cameraFor("chase", follow, 1920, 1080);
  const items = buildItems(cam, JUNCTION, FRAME, THEME, TIERS.high, 1.5);
  const has = (pred, what) => assert.ok(items.some(pred), what);
  has((i) => i.kind === "band" && i.color === THEME.fog.color && i.layer > LAYER.ROAD && i.layer < LAYER.MARKING, "fog band over the far ground");
  has((i) => i.texture === "asphalt", "textured road");
  has((i) => i.kind === "polys" && i.fill === THEME.scene.window, "window rows");
  has((i) => i.fill === THEME.scene.kerb, "kerbs");
  has((i) => i.glow === THEME.cars.ego.taillight, "the ego's tail lamps");
  has((i) => i.edge === THEME.scene.edge, "outlines");
  const low = buildItems(cam, JUNCTION, FRAME, THEME, TIERS.low, 1.5);
  assert.ok(!low.some((i) => i.kind === "polys" || i.shadow), "the low tier drops windows and shadows");
  const ctx = fakeContext();
  renderView(ctx, { x: 0, y: 0, width: 1920, height: 1080, horizon: 300, sky: THEME.sky, glow: THEME.skyGlow, ground: THEME.horizonGround, patterns: { asphalt: "P" } }, items, TIERS.high);
  const grads = ctx.calls.filter((c) => c[0] === "createLinearGradient");
  assert.ok(grads.length >= 2, "sky and fog gradients");
  assert.ok(ctx.calls.some((c) => c[0] === "set" && c[1] === "fillStyle" && c[2] === "P"), "the asphalt pattern is used");
  const lowCtx = fakeContext();
  drawItems(lowCtx, low, TIERS.low, { asphalt: "P" });
  assert.ok(!lowCtx.calls.some((c) => c[0] === "set" && c[1] === "fillStyle" && c[2] === "P"), "no texture on the low tier");
});
