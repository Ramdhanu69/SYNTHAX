import test from "node:test";
import assert from "node:assert/strict";
import { makeCamera } from "../../src/synthax/server/static/js/projection.js";
import { LAYER } from "../../src/synthax/server/static/js/drawlist.js";
import { routeAhead, resample, distanceToRect, overlayItems, STEP } from "../../src/synthax/server/static/js/overlays.js";

const THEME = { route: "R", stopLine: "S", zone: "Z", zoneEdge: "E" };
const OVERLAYS = {
  route: [[-0.275, -4], [-0.275, -0.8], [-0.275, 0.8], [-0.275, 4]],
  stop_line: [[-0.55, -0.8], [0, -0.8]],
  zone: [[-0.8, -0.8], [0.8, 0.8]],
  lanes: [],
  intent: "straight",
};
const camAt = (y) => makeCamera({ x: -0.275, y: y - 0.9, z: 0.45, yaw: Math.PI / 2, pitch: 0.3 });

test("the route ahead starts at the ego's nearest point", () => {
  const ahead = routeAhead(OVERLAYS.route, -0.2, -2);
  assert.deepEqual(ahead[0], [-0.275, -2]);
  assert.deepEqual(ahead.slice(1), OVERLAYS.route.slice(1));
  assert.deepEqual(routeAhead(OVERLAYS.route, 0, 10), [[-0.275, 4]]);
});

test("resampling keeps the ends and spaces points by the step", () => {
  const pts = resample([[0, 0], [1, 0], [1, 0.6]], 0.25);
  assert.deepEqual(pts[0], [0, 0]);
  assert.deepEqual(pts[pts.length - 1], [1, 0.6]);
  for (let i = 1; i < pts.length - 1; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    assert.ok(d <= 0.25 + 1e-9);
  }
  assert.equal(pts.length, Math.ceil(1.6 / 0.25) + 1);
});

test("distance to the zone rectangle", () => {
  assert.equal(distanceToRect(OVERLAYS.zone, 0, 0), 0);
  assert.equal(distanceToRect(OVERLAYS.zone, 0, -2), 1.2);
  assert.ok(Math.abs(distanceToRect(OVERLAYS.zone, 1.8, 1.8) - Math.SQRT2) < 1e-9);
});

test("a glowing ribbon fades ahead; stop line and zone are drawn", () => {
  const items = overlayItems(camAt(-3), OVERLAYS, [-0.275, -3], THEME);
  const ribbon = items.filter((i) => i.fill === "R");
  assert.ok(ribbon.length >= 10 && ribbon.length <= 6 / STEP + 1);
  assert.ok(ribbon.every((i) => i.glow === "R" && i.layer === LAYER.OVERLAY));
  const alphas = ribbon.map((i) => i.alpha);
  assert.deepEqual(alphas, [...alphas].sort((a, b) => b - a));
  assert.ok(items.some((i) => i.stopLine && i.kind === "poly" && i.fill === "S"));
  const zone = items.find((i) => i.zone);
  const edges = items.filter((i) => i.zoneEdge);
  assert.ok(zone && zone.alpha < 0.1, "the zone is quiet far from the ego");
  assert.ok(edges.length >= 20 && edges.every((e) => e.fill === "E" && !e.glow));
});

test("the zone is highlighted when the ego comes near", () => {
  const items = overlayItems(camAt(-1.2), OVERLAYS, [-0.275, -1.2], THEME);
  assert.ok(items.find((i) => i.zone).alpha >= 0.2);
  assert.ok(items.filter((i) => i.zoneEdge).every((e) => e.glow === "E" && e.alpha === 1));
});

test("scenes without junction overlays draw only the route", () => {
  const items = overlayItems(camAt(-3), { route: [[-0.275, -4], [-0.275, 4]], stop_line: null, zone: null, lanes: [], intent: null }, [-0.275, -3], THEME);
  assert.ok(items.length && items.every((i) => i.fill === "R"));
  assert.deepEqual(overlayItems(camAt(0), null, [0, 0], THEME), []);
});
