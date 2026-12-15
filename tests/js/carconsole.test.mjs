import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  DRIVERS, RANGE_SPEEDS, SITUATIONS, SPEED_CHOICES, driverChoice, plainStatus, situationOf, situationRequest, speedIndex,
  pickerChoices, trainedModels,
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
  assert.equal(plainStatus(f({ hud: { success: true }, done: true })), "Arrived safely");
  assert.equal(plainStatus(f({ hud: { collided_with: "bot3" }, done: true })), "Crashed into another car");
  assert.equal(plainStatus(f({ hud: { collided_with: "wall" }, done: true })), "Crashed into a wall");
  assert.equal(plainStatus(f({ done: true })), "Ran out of time");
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
