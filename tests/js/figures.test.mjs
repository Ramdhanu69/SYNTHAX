import test from "node:test";
import assert from "node:assert/strict";
import { makeCamera } from "../../src/synthax/server/static/js/projection.js";
import { LAYER } from "../../src/synthax/server/static/js/drawlist.js";
import { pedestrianItems, poleItems, figureItems } from "../../src/synthax/server/static/js/figures.js";
import {
  radialSpeed, formatSpeed, labelText, objectShape, screenBox, bracketLines, annotationItems,
} from "../../src/synthax/server/static/js/annotations.js";

const cam = makeCamera({ x: 0, y: -1, z: 0.45, yaw: Math.PI / 2, pitch: 0.3, width: 640, height: 360 });
const STYLES = { pedestrian: { body: "pb", bodySide: "ps", head: "ph" }, pole: { top: "qt", side: "qs" } };
const THEME = { risk: ["r0", "r1", "r2"], labelBackground: "bg" };
const SCENE = { obstacles: [{ id: "pole", shape: "cylinder", center: [0.4, 1.5], radius: 0.03, height: 2.0, tag: "" }] };
const FRAME = {
  vehicles: [
    { id: "ego", kind: "ego", pose: [0, 0, Math.PI / 2], size: [0.25, 0.12], active: true },
    { id: "bot1", kind: "actor", pose: [0, 2, -Math.PI / 2], size: [0.25, 0.12], active: true },
    { id: "ped", kind: "actor", pose: [-0.4, 1, 0], size: [0.06, 0.06], active: true },
  ],
  objects: [
    { id: "ped", kind: "pedestrian", position: [1, 0.4], velocity: [0, 0], distance: 1.08, tca: 0, dca: 1.08, risk: 1 },
    { id: "bot1", kind: "car", position: [2, 0], velocity: [-1.5, 0], distance: 2.0, tca: 1.33, dca: 0, risk: 2 },
    { id: "pole", kind: "obstacle", position: [1.5, -0.4], velocity: [0, 0], distance: 1.55, tca: 0, dca: 1.55, risk: 0 },
  ],
};

test("a pedestrian is a body cylinder under a head, sharing one depth", () => {
  const items = pedestrianItems(cam, 0, 1, STYLES.pedestrian, 8);
  assert.ok(items.some((i) => i.fill === "ps") && items.some((i) => i.fill === "pb") && items.some((i) => i.fill === "ph"));
  assert.ok(items.every((i) => i.layer === LAYER.SOLID && i.depth === items[0].depth));
  assert.ok(items.filter((i) => i.fill === "ps").length <= 5); // about half the sides face the camera
});

test("poles are cylinders capped in height; figures come from frame and scene", () => {
  const items = poleItems(cam, SCENE.obstacles[0], STYLES.pole, 12);
  assert.ok(items.some((i) => i.fill === "qs"));
  const all = figureItems(cam, FRAME, SCENE, STYLES);
  assert.ok(all.some((i) => i.fill === "pb") && all.some((i) => i.fill === "qs"));
  assert.ok(!figureItems(cam, { ...FRAME, objects: [] }, { obstacles: [] }, STYLES).length);
});

test("label text: kind, distance and closing speed", () => {
  assert.equal(radialSpeed(FRAME.objects[1]), -1.5);
  assert.equal(formatSpeed(-1.5), "−1.50 m/s");
  assert.equal(formatSpeed(0.004), "0.00 m/s");
  assert.equal(formatSpeed(0.2), "+0.20 m/s");
  assert.equal(labelText(FRAME.objects[1]), "car 2.0 m −1.50 m/s");
  assert.equal(radialSpeed({ position: [0, 0], velocity: [1, 1] }), 0);
});

test("shapes and screen boxes for each kind", () => {
  for (const obj of FRAME.objects) {
    const box = screenBox(cam, objectShape(obj, FRAME, SCENE));
    assert.ok(box[0] < box[2] && box[1] < box[3], obj.id);
  }
  assert.equal(objectShape({ id: "nope", kind: "car" }, FRAME, SCENE), null);
  const behind = { footprint: [[0, -3], [0.1, -3], [0.1, -2.9]], height: 0.1 };
  assert.equal(screenBox(cam, behind), null);
});

test("brackets are eight corner strokes outside the box", () => {
  const lines = bracketLines([10, 20, 110, 70], 2);
  assert.equal(lines.length, 8);
  for (const [[ax, ay], [bx, by]] of lines) {
    assert.ok(ax === bx || ay === by);
    for (const [x, y] of [[ax, ay], [bx, by]]) assert.ok(x >= 8 && x <= 112 && y >= 18 && y <= 72);
  }
});

test("annotations colour brackets and labels by risk", () => {
  const items = annotationItems(cam, FRAME, SCENE, THEME);
  const labels = items.filter((i) => i.kind === "text");
  assert.equal(labels.length, 3);
  const car = labels.find((l) => l.text.startsWith("car"));
  assert.equal(car.color, "r2");
  assert.equal(labels.find((l) => l.text.startsWith("pedestrian")).color, "r1");
  assert.equal(labels.find((l) => l.text.startsWith("obstacle")).color, "r0");
  assert.ok(items.every((i) => i.layer === LAYER.LABEL));
  assert.equal(items.filter((i) => i.kind === "line" && i.stroke === "r2").length, 8);
  assert.ok(labels.every((l) => l.background === "bg"));
  const glyphs = items.filter((i) => i.glyph);
  assert.deepEqual(glyphs.map((g) => [g.glyph, g.pts.length, g.fill]).sort(), [["circle", 12, "r0"], ["diamond", 4, "r2"], ["triangle", 3, "r1"]]);
});
