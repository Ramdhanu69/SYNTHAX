import test from "node:test";
import assert from "node:assert/strict";
import { makeCamera } from "../../src/synthax/server/static/js/projection.js";
import { sortItems, LAYER } from "../../src/synthax/server/static/js/drawlist.js";
import { carItems, vehicleItems } from "../../src/synthax/server/static/js/vehicles.js";

const STYLE = (tag) => ({ body: tag + "-body", bodySide: tag + "-side", cabin: tag + "-cabin", cabinSide: tag + "-cside", light: tag + "-light", shadow: "shadow" });
const STYLES = { ego: STYLE("ego"), actor: STYLE("bot") };
// Chase camera behind an ego at the origin heading north.
const cam = makeCamera({ x: 0, y: -1, z: 0.45, yaw: Math.PI / 2, pitch: 0.3 });
const car = (id, kind, x, y, yaw = Math.PI / 2, active = true) => ({ id, kind, pose: [x, y, yaw], size: [0.25, 0.12], active });

test("a car is a body and a cabin sharing one depth; the ego adds a light bar", () => {
  const bot = carItems(cam, [0, 1, Math.PI / 2], [0.25, 0.12], STYLE("bot"));
  const solids = bot.filter((i) => i.layer === LAYER.SOLID);
  assert.ok(solids.some((i) => i.fill === "bot-body") && solids.some((i) => i.fill === "bot-cabin"));
  assert.ok(solids.every((i) => i.depth === solids[0].depth));
  assert.ok(!bot.some((i) => i.fill === "bot-light"));
  const ego = carItems(cam, [0, 1, Math.PI / 2], [0.25, 0.12], STYLE("ego"), true);
  assert.ok(ego.some((i) => i.fill === "ego-light"));
  const shadow = ego.find((i) => i.shadow);
  assert.ok(shadow && shadow.layer < LAYER.SOLID);
});

test("the painter's algorithm draws the far car first and each car body before its cabin", () => {
  const frame = { vehicles: [car("ego", "ego", 0, 0), car("bot1", "actor", 0, 2.5), car("bot2", "actor", 0.3, 1.2)], objects: [] };
  const sorted = sortItems(vehicleItems(cam, frame, STYLES)).filter((i) => i.layer === LAYER.SOLID);
  const firstEgo = sorted.findIndex((i) => i.fill.startsWith("ego"));
  assert.ok(sorted.slice(firstEgo).every((i) => i.fill.startsWith("ego")), "the nearest car is drawn last");
  const depths = sorted.map((i) => i.depth);
  assert.deepEqual(depths, [...depths].sort((a, b) => b - a));
  const ego = sorted.slice(firstEgo).map((i) => i.fill);
  assert.ok(ego.indexOf("ego-body") < ego.indexOf("ego-cabin") && ego.indexOf("ego-cabin") < ego.indexOf("ego-light"));
});

test("inactive, far and pedestrian vehicles are left out", () => {
  const frame = {
    vehicles: [car("ego", "ego", 0, 0), car("gone", "actor", 0, 1, 0, false), car("far", "actor", 0, 30), car("walker", "actor", 0.5, 1)],
    objects: [{ id: "walker", kind: "pedestrian" }],
  };
  const fills = new Set(vehicleItems(cam, frame, STYLES).map((i) => i.fill));
  assert.ok(fills.has("ego-body"));
  assert.ok(!fills.has("bot-body"));
});
