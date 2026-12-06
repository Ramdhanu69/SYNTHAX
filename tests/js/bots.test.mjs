import test from "node:test";
import assert from "node:assert/strict";
import { fakeContext } from "./fakectx.mjs";
import { makeCamera, project } from "../../src/synthax/server/static/js/projection.js";
import { THEME, botColor } from "../../src/synthax/server/static/js/theme.js";
import { vehicleItems } from "../../src/synthax/server/static/js/vehicles.js";
import { annotationItems, labelText } from "../../src/synthax/server/static/js/annotations.js";
import { botText, drawHud, hudModel } from "../../src/synthax/server/static/js/hud.js";
import {
  BLANK, BOT_DRIVERS, MAX_BOTS, NEW_BOT, botDriverOptions, botRows, chooseSlot, isSlot, slotChoices, trainedBots,
} from "../../src/synthax/server/static/js/carconsole.js";
import { freeCamera, freeFollow, freeTarget, makeFree, pickVehicle } from "../../src/synthax/server/static/js/camera.js";

const cam = makeCamera({ x: 0, y: -1, z: 0.45, yaw: Math.PI / 2, pitch: 0.3 });
const car = (id, kind, x, y, extra = {}) => ({ id, kind, pose: [x, y, Math.PI / 2], size: [0.25, 0.12], active: true, ...extra });
const FRAME = {
  vehicles: [car("ego", "ego", 0, 0), car("bot0", "actor", 0.4, 1.5), car("extra1", "actor", -0.4, 1.5, { driver: "path" })],
  objects: [
    { id: "extra1", kind: "car", driver: "path", position: [1.5, 0.4], velocity: [0, 0], distance: 1.55, risk: 0 },
    { id: "bot0", kind: "car", position: [1.5, -0.4], velocity: [0, 0], distance: 1.55, risk: 0 },
  ],
  bots: [{ id: "extra1", driver: "path", status: "following the route", active: true }],
  hud: {},
};

test("each extra bot has its own colour; other vehicles have none", () => {
  assert.deepEqual([1, 2, 3, 4].map((i) => botColor(`extra${i}`)), THEME.bots);
  assert.equal(new Set(THEME.bots).size, 4);
  for (const id of ["ego", "bot0", "extra", "extra0", null]) assert.equal(botColor(id), null);
});

test("an extra bot's car body wears its colour", () => {
  const styles = { ego: { body: "ego-body" }, actor: { body: "bot-body", cabin: "bot-cabin" } };
  const drawn = (i) => JSON.stringify(vehicleItems(cam, { ...FRAME, vehicles: [FRAME.vehicles[i]] }, styles));
  assert.ok(drawn(2).includes(THEME.bots[0]), "the bot's colour");
  assert.ok(!drawn(1).includes(THEME.bots[0]) && drawn(1).includes("bot-body"), "other actors keep theirs");
});

test("brackets of an extra bot wear its colour and its label names the driver", () => {
  assert.equal(labelText(FRAME.objects[0]), "extra1 (path) 1.6 m 0.00 m/s");
  assert.equal(labelText(FRAME.objects[1]), "car 1.6 m 0.00 m/s");
  const items = annotationItems(cam, FRAME, { obstacles: [] }, THEME);
  const lines = items.filter((it) => it.kind === "line");
  assert.equal(lines.length, 16);
  assert.deepEqual(new Set(lines.slice(0, 8).map((l) => l.stroke)), new Set([THEME.bots[0]]));
  assert.deepEqual(new Set(lines.slice(8).map((l) => l.stroke)), new Set([THEME.risk[0]]));
  const texts = items.filter((it) => it.kind === "text");
  assert.equal(texts[0].color, THEME.risk[0], "the label keeps the risk colour");
});

test("the HUD lists the extra bots with their driver, status and colour", () => {
  assert.equal(botText(FRAME.bots[0]), "extra1 · path · following the route");
  assert.deepEqual(hudModel(FRAME).bots, [{ text: "extra1 · path · following the route", color: THEME.bots[0] }]);
  assert.deepEqual(hudModel({ hud: {} }).bots, []);
  const ctx = fakeContext();
  drawHud(ctx, FRAME, 800, 600, THEME.hud);
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === "extra1 · path · following the route"));
});

test("the bots panel offers the drivers, then trained models, and numbers the bots", () => {
  assert.equal(MAX_BOTS, 4);
  assert.deepEqual(BOT_DRIVERS.map((d) => d.driver), ["oracle", "path", "blank"]);
  const models = [{ id: "npz:car_a", kind: "npz", name: "car_a", activation: "tanh", layers: [39, 64, 2], compatible: true }];
  assert.deepEqual(botDriverOptions(models).map((o) => o.driver), ["oracle", "path", "blank", "model:npz:car_a"]);
  assert.equal(botDriverOptions(models)[3].label, "Model: car_a (tanh 39-64-2)");
  assert.deepEqual(botRows(["path", "blank"]), [
    { id: "extra1", driver: "path", color: THEME.bots[0] },
    { id: "extra2", driver: "blank", color: THEME.bots[1] },
  ]);
});

test("the free camera follows an extra bot that is clicked", () => {
  let f = makeFree(0, 0, 0);
  const view = freeCamera(f, freeTarget(f, FRAME), 800, 600);
  const at = project(view, [-0.4, 1.5, 0.05]);
  const picked = pickVehicle(view, FRAME, at[0], at[1]);
  assert.equal(picked, "extra1");
  f = freeFollow(f, picked);
  assert.deepEqual(freeTarget(f, FRAME), [-0.4, 1.5]);
});

test("a blank bot can be given a trained bot, newest first, or a new one can be trained", () => {
  const goal = (id, created, extra = {}) => ({
    id, kind: "npz", name: id, manifest: { env_id: "Synthax-Goal-v0" }, compatible: true,
    record: { map_name: "Narrow gap", steps: 800000, created }, ...extra,
  });
  const models = [
    { id: "oracle", kind: "builtin", compatible: true },
    { id: "npz:car_a", kind: "npz", name: "car_a", manifest: { env_id: "Synthax-Car-v0" }, compatible: true },
    goal("npz:old", "2026-12-01T10:00:00"),
    goal("npz:new", "2026-12-06T09:00:00", { record: { map_name: "junction", steps: 3500000, created: "2026-12-06T09:00:00" } }),
    goal("npz:misfit", "2026-12-07T09:00:00", { compatible: false }),
    goal("npz:bare", "2026-12-08T09:00:00", { record: undefined }),
  ];
  assert.deepEqual(trainedBots(models), [
    { driver: "model:npz:new", label: "Trained on junction · 3,500,000 steps" },
    { driver: "model:npz:old", label: "Trained on Narrow gap · 800,000 steps" },
  ]);
  assert.deepEqual(slotChoices(models).map((o) => o.driver), [BLANK, "model:npz:new", "model:npz:old", NEW_BOT]);
  assert.deepEqual(slotChoices([]).map((o) => o.driver), [BLANK, NEW_BOT], "with no trained bot it stays a placeholder");
  assert.ok(isSlot(models, "blank") && isSlot(models, "model:npz:old"));
  assert.ok(!isSlot(models, "path") && !isSlot(models, "model:npz:car_a"));
  const bots = ["path", "blank"];
  assert.deepEqual(chooseSlot(bots, 1, "model:npz:new"), { bots: ["path", "model:npz:new"], train: false });
  assert.deepEqual(chooseSlot(bots, 1, NEW_BOT), { bots, train: true });
  assert.deepEqual(chooseSlot(["model:npz:new"], 0, BLANK), { bots: ["blank"], train: false });
  assert.deepEqual(bots, ["path", "blank"], "the list is not changed in place");
});
