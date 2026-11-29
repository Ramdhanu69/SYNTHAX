import test from "node:test";
import assert from "node:assert/strict";
import { makeCamera } from "../../src/synthax/server/static/js/projection.js";
import {
  LAYER, OBSTACLE_HEIGHT, sortItems, prism, boxFootprint, circleFootprint, strip, sceneItems, groundLine, dashes, text,
} from "../../src/synthax/server/static/js/drawlist.js";

const COLORS = { ground: "g", road: "r", laneLine: "l", obstacleTop: "ot", obstacleSide: "os", wallTop: "wt", wallSide: "ws" };
// Camera 2 m south of the origin, 1 m up, looking north.
const cam = () => makeCamera({ x: 0, y: -2, z: 1, yaw: Math.PI / 2, pitch: 0.35, width: 640, height: 360 });

const SCENE = {
  bounds: { min: [-5, -5], max: [5, 5] },
  paths: [
    { id: "lane_s_in", kind: "lane", width: 0.55, points: [[-0.275, -4.5], [-0.275, -0.8]] },
    { id: "ego_route", kind: "route", width: 0.55, points: [[-0.275, -4], [-0.275, 4]] },
  ],
  obstacles: [
    { id: "near_block", shape: "box", center: [2, 2], half_extents: [1, 1], yaw: 0, height: 2.0, tag: "building" },
    { id: "far_block", shape: "box", center: [40, 40], half_extents: [1, 1], yaw: 0, height: 2.0, tag: "building" },
    { id: "wall_top", shape: "box", center: [0, 5.15], half_extents: [5.3, 0.15], yaw: 0, height: 0.5, tag: "boundary" },
  ],
  overlays: { zone: [[-0.8, -0.8], [0.8, 0.8]] },
};

test("items sort by layer, then far to near, then build order", () => {
  const items = [
    { layer: LAYER.SOLID, depth: 1, order: 0, id: "near" },
    { layer: LAYER.SOLID, depth: 5, order: 1, id: "far top" },
    { layer: LAYER.SOLID, depth: 5, order: 0, id: "far side" },
    { layer: LAYER.GROUND, depth: 0.1, order: 0, id: "ground" },
    { layer: LAYER.LABEL, depth: 9, order: 0, id: "label" },
  ];
  assert.deepEqual(sortItems(items).map((i) => i.id), ["ground", "far side", "far top", "near", "label"]);
});

test("footprints are counter-clockwise", () => {
  const area = (pts) => pts.reduce((s, [x, y], i) => { const [u, v] = pts[(i + 1) % pts.length]; return s + x * v - u * y; }, 0) / 2;
  assert.ok(Math.abs(area(boxFootprint(0, 0, 1, 0.5, 0.7)) - 2) < 1e-9);
  assert.ok(area(circleFootprint(0, 0, 1, 12)) > 2.9);
});

test("a prism shows the faces toward the camera and its top, all at one depth", () => {
  const c = cam();
  const faces = prism(c, boxFootprint(0, 1, 0.5, 0.5), 0, 0.2, { top: "T", side: "S" });
  // From the south and above: the south face and the top only.
  assert.equal(faces.length, 2);
  assert.deepEqual(faces.map((f) => f.fill), ["S", "T"]);
  assert.ok(faces.every((f) => f.layer === LAYER.SOLID && f.depth === faces[0].depth));
  const fromSide = prism(makeCamera({ x: 3, y: 0, z: 1, yaw: Math.PI, pitch: 0.3 }), boxFootprint(0, 0, 0.5, 0.5, 0.3), 0, 0.2, { top: "T", side: "S" });
  assert.equal(fromSide.filter((f) => f.fill === "S").length, 2); // a turned box shows two sides
  const below = prism(makeCamera({ x: 0, y: -2, z: 0.1, yaw: Math.PI / 2, pitch: 0 }), boxFootprint(0, 1, 0.5, 0.5), 0, 0.2, { top: "T", side: "S" });
  assert.ok(!below.some((f) => f.fill === "T"));
});

test("a strip covers its polyline at the given width", () => {
  const [q] = strip([[0, 0], [2, 0]], 0.5);
  assert.deepEqual(q, [[0, -0.25], [2, -0.25], [2, 0.25], [0, 0.25]]);
});

test("the scene gives ground, roads, dashed lane edges and low nearby obstacles", () => {
  const items = sceneItems(cam(), SCENE, COLORS);
  const by = (pred) => items.filter(pred);
  assert.equal(by((i) => i.fill === "g").length, 1);
  assert.equal(by((i) => i.fill === "r" && i.layer === LAYER.ROAD).length, 2); // one lane quad and the zone
  const dashed = by((i) => i.lane);
  // Two 3.7 m edges in 0.24 m dash periods (16 each), less the dashes behind the camera.
  assert.ok(dashed.length >= 10 && dashed.length < 2 * 16, String(dashed.length));
  assert.ok(dashed.every((l) => l.kind === "poly" && l.fill === "l" && l.layer === LAYER.MARKING));
  assert.ok(by((i) => i.fill === "ot").length >= 1, "the near building is drawn");
  assert.ok(by((i) => i.fill === "wt" || i.fill === "ws").length >= 1, "the wall is drawn");
  // The far building is out of range: only the near one's faces (at most two sides and a top).
  assert.ok(by((i) => i.fill === "ot" || i.fill === "os").length <= 3);
});

test("obstacles are low prisms whatever their height", () => {
  const low = { ...SCENE, obstacles: SCENE.obstacles.map((o) => ({ ...o, height: OBSTACLE_HEIGHT })) };
  assert.deepEqual(sceneItems(cam(), SCENE, COLORS), sceneItems(cam(), low, COLORS));
});

test("dashes cover a line in painted pieces", () => {
  const d = dashes([0, 0], [1, 0], 0.3, 0.2);
  assert.deepEqual(d.map(([a, b]) => [a[0], b[0]]), [[0, 0.3], [0.5, 0.8]]);
  assert.deepEqual(dashes([0, 0], [0, 0.25], 0.3, 0.2), [[[0, 0], [0, 0.25]]]);
});

test("ground lines are quads that narrow with distance; text projects; both vanish behind", () => {
  const c = cam();
  const near = groundLine(c, [-0.5, 0], [0.5, 0], 0.05, { fill: "w" }), far = groundLine(c, [-0.5, 3], [0.5, 3], 0.05, { fill: "w" });
  const height = (i) => Math.max(...i.pts.map((p) => p[1])) - Math.min(...i.pts.map((p) => p[1]));
  assert.ok(near.kind === "poly" && height(near) > height(far));
  assert.equal(groundLine(c, [0, -5], [0, -4], 0.1, { fill: "w" }), null);
  const t = text(c, [0, 0, 0], "hi", { color: "w" });
  assert.equal(t.kind, "text"); assert.equal(t.text, "hi"); assert.equal(t.layer, LAYER.LABEL);
  assert.equal(text(c, [0, -5, 0], "behind", {}), null);
});
