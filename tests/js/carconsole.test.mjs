import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  DRIVERS, RANGE_SPEEDS, SITUATIONS, SPEED_CHOICES, driverChoice, plainStatus, situationOf, situationRequest, speedIndex,
  pickerChoices, trainedModels, endText, FIT_TEXT, MAP_WARNING, mapContext, mapFit, mapWarning, trainedOn,
} from "../../src/synthax/server/static/js/carconsole.js";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const html = readFileSync(new URL("index.html", STATIC), "utf8");
const JARGON = /oracle|seed|policy|npz|traffic level|lidar|episode|reward|actor|ego\b|driver_status/i;

test("three situations on the junction, from quiet to rush hour", () => {
  assert.deepEqual(SITUATIONS.map((s) => [s.title, s.traffic]), [["Quiet road", 1], ["Busy junction", 2], ["Rush hour", 3]]);
  assert.deepEqual(situationRequest(SITUATIONS[2], 7, "oracle"),
    { scene: "junction", seed: 7, driver: "oracle", params: { seed: 7, traffic_level: 3 } });
  assert.equal(situationOf({ hud: { traffic_level: 2 } }).id, "busy");
  assert.equal(situationOf({ hud: { traffic_level: 0 } }), null, "no traffic is an Advanced choice");
  assert.equal(situationOf({ hud: {} }), null, "scenes without traffic");
  assert.equal(situationOf(null), null);
});

test("who drives: the expert, a trained model or a random driver", () => {
  assert.deepEqual(DRIVERS.map((d) => d.title), ["Expert driver", "A trained model", "Random driver"]);
  assert.equal(driverChoice("oracle"), "expert");
  assert.equal(driverChoice("random"), "random");
  assert.equal(driverChoice("model:npz:car_a_v1"), "model");
  assert.equal(driverChoice("model:oracle"), "model");
  assert.equal(driverChoice("zero"), null);
  assert.equal(driverChoice("policy:runs/x.zip"), null);
});

test("the model picker lists trained models that fit, not the built-ins", () => {
  const models = [
    { id: "oracle", kind: "builtin", name: "oracle", compatible: true },
    { id: "npz:car_a", kind: "npz", name: "car_a", activation: "tanh", layers: [39, 64, 2], compatible: true },
    { id: "npz:misfit", kind: "npz", name: "misfit", compatible: false },
    { id: "npz:broken", kind: "npz", error: "bad file" },
    { id: "policy-file", kind: "policy-file", name: "my policy", compatible: null },
  ];
  assert.deepEqual(trainedModels(models), [
    { driver: "model:npz:car_a", label: "car_a (tanh 39-64-2)" },
    { driver: "model:policy-file", label: "my policy" },
  ]);
  assert.deepEqual(trainedModels([]), []);
});

test("console speeds are steps of the app's speed slider", () => {
  const app = readFileSync(new URL("app.js", STATIC), "utf8");
  const m = /const SPEEDS = \[([^\]]+)\];/.exec(app);
  assert.deepEqual(m[1].split(",").map(Number), RANGE_SPEEDS);
  assert.deepEqual(SPEED_CHOICES.map((s) => s.label), ["Slow", "Normal", "Fast", "Very fast"]);
  for (const s of SPEED_CHOICES) assert.ok(speedIndex(s.value) >= 0, s.label);
  assert.equal(speedIndex(1), 4);
  assert.equal(speedIndex(5), -1);
});

test("the status line says what happens in plain words", () => {
  const f = (over) => ({ step: 40, running: true, done: false, driver_status: "", driver_error: null, hud: {}, ...over });
  assert.equal(plainStatus(null), "Getting ready");
  assert.equal(plainStatus(f({ running: false, step: 0 })), "Ready: press Play");
  assert.equal(plainStatus(f({ running: false })), "Paused");
  assert.equal(plainStatus(f({ driver_status: "approaching" })), "Driving up to the junction");
  assert.equal(plainStatus(f({ driver_status: "stopped at the line, yielding to cross traffic" })), "Waiting for cross traffic");
  assert.equal(plainStatus(f({ driver_status: "clearing the junction" })), "Crossing the junction");
  assert.equal(plainStatus(f({ driver_status: "going" })), "Driving on");
  assert.equal(plainStatus(f({ driver_status: "" })), "Driving");
  assert.equal(plainStatus(f({ driver_status: "model after 120,000 steps" })), "Driving: model after 120,000 steps");
  assert.equal(plainStatus(f({ hud: { success: true }, done: true })), "Arrived safely. Press Restart.");
  assert.equal(plainStatus(f({ hud: { collided_with: "bot3" }, done: true })), "Crashed into another car. Press Restart.");
  assert.equal(plainStatus(f({ hud: { collided_with: "wall" }, done: true })), "Crashed into a wall. Press Restart.");
  assert.equal(plainStatus(f({ done: true })), "Ran out of time. Press Restart.");
  assert.equal(plainStatus(f({ driver_error: "bad output" })), "The model stopped working: bad output");
});

test("the default view has no jargon; everything else sits under a closed Advanced", () => {
  const [before, rest] = html.split('<details id="advanced">');
  const consoleHtml = before.slice(before.indexOf('<section id="console"'));
  const words = [...SITUATIONS, ...DRIVERS].flatMap((x) => [x.title, x.text]).concat(SPEED_CHOICES.map((s) => s.label));
  for (const w of words) assert.doesNotMatch(w, JARGON, w);
  assert.doesNotMatch(consoleHtml.replace(/id="[^"]*"/g, ""), JARGON);
  assert.ok(!/<details id="advanced" open/.test(html));
  for (const id of ["seed", "scene-select", "eval-start", "compare-open", "episode-list", "model-file", "record", "trace-play", "build-mode", "start", "step"]) {
    assert.ok(rest.includes(`id="${id}"`), `${id} is under Advanced`);
  }
  for (const id of ["situations", "drivers", "model-pick", "c-play", "c-pause", "c-restart", "c-speed", "plain-status"]) {
    assert.ok(consoleHtml.includes(`id="${id}"`), id);
  }
});

test("the path follower's status reads in plain words", () => {
  const frame = (driver_status) => ({ running: true, step: 5, hud: {}, driver_status });
  assert.equal(plainStatus(frame("following the route")), "Following the route");
  assert.equal(plainStatus(frame("stopped, the route is blocked")), "Stopped: the route is blocked");
  assert.equal(plainStatus(frame("slowing for an obstacle ahead")), "Slowing: something is in the way");
});

test("the model picker names the model that is driving, also a training run's", () => {
  const choices = [{ driver: "model:npz:goal_gap_s0", label: "goal goal_gap_s0" }];
  assert.equal(pickerChoices(choices, "model:npz:goal_gap_s0"), choices);
  assert.equal(pickerChoices(choices, "oracle"), choices);
  assert.deepEqual(pickerChoices(choices, "model:run:app-x/latest"), [{ driver: "model:run:app-x/latest", label: "run:app-x/latest" }, ...choices]);
});

const HASH = "0123456789abcdef".repeat(4);
const goalModels = [
  { id: "npz:other", kind: "npz", name: "other", compatible: true, record: { map: "custom_maps/x.json", map_hash: "f".repeat(64), steps: 5 } },
  { id: "npz:none", kind: "npz", name: "none", compatible: true },
  { id: "npz:jct", kind: "npz", name: "jct", compatible: true, record: { map: "junction", map_name: "junction", map_hash: null } },
  { id: "npz:mine", kind: "npz", name: "mine", compatible: true, record: { map: "custom_maps/m.json", map_hash: HASH } },
];

test("the map check says what each model was trained on, against the map in use", () => {
  assert.deepEqual(mapContext("junction"), { junction: true });
  assert.deepEqual(mapContext("upload:" + HASH.slice(0, 16)), { hash: HASH.slice(0, 16) });
  for (const id of ["file:corridor", "level", "upload:xyz", "drone", undefined]) assert.equal(mapContext(id), null, String(id));
  assert.deepEqual(goalModels.map(trainedOn), ["f".repeat(64), null, "junction", HASH]);
  const custom = mapContext("upload:" + HASH.slice(0, 16));
  assert.deepEqual(goalModels.map((m) => mapFit(m, custom).kind), ["other", "unknown", "junction", "same"]);
  assert.deepEqual(goalModels.map((m) => mapFit(m, custom).match), [false, null, false, true]);
  assert.deepEqual(goalModels.map((m) => mapFit(m, { junction: true }).match), [false, null, true, false]);
  assert.deepEqual(Object.values(FIT_TEXT), ["trained on this map", "trained on the junction", "trained on a different map", "map unknown"]);
});

test("matching models come first, and each label ends with what it was trained on", () => {
  const onMap = trainedModels(goalModels, mapContext("upload:" + HASH.slice(0, 16)));
  assert.deepEqual(onMap.map((m) => m.driver), ["model:npz:mine", "model:npz:other", "model:npz:none", "model:npz:jct"]);
  assert.deepEqual(onMap.map((m) => m.label.split(" · ").pop()), ["trained on this map", "trained on a different map", "map unknown", "trained on the junction"]);
  assert.deepEqual(trainedModels(goalModels, { junction: true }).map((m) => m.driver), ["model:npz:jct", "model:npz:other", "model:npz:none", "model:npz:mine"]);
  assert.deepEqual(trainedModels(goalModels).map((m) => m.driver), goalModels.map((m) => "model:" + m.id), "no map in use: unmarked, same order");
});

test("a model trained on another map gets a plain warning, and can still be chosen", () => {
  const choices = trainedModels(goalModels, { junction: true });
  assert.equal(MAP_WARNING, "This bot was trained on another map and will probably fail here");
  assert.equal(mapWarning(choices, "model:npz:other"), MAP_WARNING);
  assert.equal(mapWarning(choices, "model:npz:mine"), MAP_WARNING);
  for (const ok of ["model:npz:jct", "model:npz:none", "oracle"]) assert.equal(mapWarning(choices, ok), "", ok);
  assert.equal(mapWarning([{ value: "model:x", match: false }], "model:x"), MAP_WARNING, "the editor's options say `value`");
  assert.ok(html.includes('id="model-warn"') && html.includes('id="editor-driver-warn"'));
});

test("after an attempt ends the status line says what happened and what comes next", () => {
  const ended = (hud) => ({ done: true, running: false, step: 90, hud });
  const wall = ended({ collided_with: "wall" }), car = ended({ collided_with: "bot2" });
  assert.equal(endText(wall, true), "Crashed into a wall. Trying again in a moment.");
  assert.equal(endText(wall, false), "Crashed into a wall. Press Restart.");
  assert.equal(endText(car, true), "Crashed into another car. Trying again in a moment.");
  assert.equal(endText(ended({ success: true }), true), "Arrived safely. Trying again in a moment.");
  assert.equal(endText(ended({ success: true }), false), "Arrived safely. Press Restart.");
  assert.equal(endText(ended({}), true), "Ran out of time. Trying again in a moment.");
  assert.equal(endText(ended({}), false), "Ran out of time. Press Restart.");
  assert.equal(endText(ended({ success: true, collided_with: "wall" }), false), "Crashed into a wall. Press Restart.", "a crash outranks arriving, as in the tally");
  assert.equal(plainStatus(wall, true), "Crashed into a wall. Trying again in a moment.");
  assert.equal(plainStatus(wall), "Crashed into a wall. Press Restart.", "off by default");
  assert.equal(plainStatus({ running: true, step: 5, hud: {}, driver_status: "going" }, true), "Driving on", "nothing changes while it drives");
  assert.equal(plainStatus({ running: false, step: 5, hud: {} }, true), "Paused");
});
