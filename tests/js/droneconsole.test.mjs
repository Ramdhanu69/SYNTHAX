import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  DRONE_SCENES, MAX_SEED, SPEEDS, driverOptions, hudText, isDroneModel, parseSeed, sessionRequest, speedLabel, statusLine,
} from "../../src/synthax/server/static/js/droneconsole.js";
import { RESTART_DELAY, defaultOn, newLoop, observe, triesText } from "../../src/synthax/server/static/js/keeptrying.js";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const html = readFileSync(new URL("index.html", STATIC), "utf8");
const view = readFileSync(new URL("js/droneview.js", STATIC), "utf8");

test("the three scene cards name the server's drone scenes", () => {
  assert.deepEqual(DRONE_SCENES.map((s) => s.id), ["field_easy", "field_dense", "tunnel"]);
  assert.deepEqual(DRONE_SCENES.map((s) => s.title), ["Obstacle field, easy", "Obstacle field, dense", "Tunnel"]);
  assert.ok(DRONE_SCENES.every((s) => s.text.length > 10));
});

test("who flies: the autopilot, trained drone models with their stage, then random", () => {
  assert.deepEqual(driverOptions([]), [
    { value: "autopilot", label: "Autopilot" },
    { value: "", label: "A trained model (no drone model trained yet)", disabled: true },
    { value: "random", label: "Random" },
  ]);
  assert.ok(html.includes("listed here once a drone training run has finished (docs/DRONE_TRAINING.md)"));
  const drone = { env_id: "Synthax-Drone-v0", obs_dim: 33, stage: "d2" };
  const models = [
    { id: "random", kind: "builtin", compatible: true },
    { id: "oracle", kind: "builtin", compatible: false },
    { id: "npz:flyer", kind: "npz", name: "flyer", compatible: true, manifest: { obs_dim: 33 }, record: drone },
    { id: "npz:nostage", kind: "npz", name: "nostage", compatible: true, manifest: { obs_dim: 33 }, record: { ...drone, stage: undefined } },
    { id: "npz:upload", kind: "npz", name: "upload", compatible: true, manifest: { obs_dim: 33 } }, // no sidecar
    { id: "npz:carlike", kind: "npz", name: "carlike", compatible: true, manifest: { obs_dim: 33 }, record: { ...drone, env_id: "Synthax-Goal-v0" } },
    { id: "npz:wrongsize", kind: "npz", name: "wrongsize", compatible: true, manifest: { obs_dim: 33 }, record: { ...drone, obs_dim: 24 } },
    { id: "npz:carbot", kind: "npz", name: "carbot", compatible: false, manifest: { obs_dim: 24 }, record: drone },
  ];
  const options = driverOptions(models);
  assert.deepEqual(options.map((o) => o.value), ["autopilot", "model:npz:flyer", "model:npz:nostage", "random"]);
  assert.equal(options[1].label, "A trained model: flyer (reached stage d2)");
  assert.equal(options[2].label, "A trained model: nostage");
  assert.ok(isDroneModel(models[2]) && !isDroneModel(models[4]) && !isDroneModel({}));
});

test("the seed box takes whole numbers from 0 to the largest seed", () => {
  assert.equal(parseSeed("12"), 12);
  assert.equal(parseSeed(" 7 "), 7);
  assert.equal(parseSeed(String(MAX_SEED)), MAX_SEED);
  for (const bad of ["", "-1", "1.5", "abc", "1e3", String(MAX_SEED + 1), null]) assert.equal(parseSeed(bad), null, String(bad));
});

test("a session request for the server, speeds and their labels", () => {
  assert.deepEqual(sessionRequest("tunnel", 4, "autopilot"), { scene: "drone", params: { scene: "tunnel" }, seed: 4, driver: "autopilot" });
  assert.deepEqual(SPEEDS.map(speedLabel), ["Half speed", "Real time", "2x faster", "4x faster"]);
});

test("the status line and the readout in plain words", () => {
  assert.equal(statusLine(null), "Getting ready");
  assert.equal(statusLine({ driver_status: "slowing for a gap" }), "Slowing for a gap");
  assert.equal(statusLine({ driver_status: "crashed into an obstacle", done: true }), "Crashed into an obstacle. Press Restart.");
  assert.equal(statusLine({ driver_status: "arrived", done: true }, true), "Arrived. Trying again in a moment.");
  assert.equal(statusLine({ driver_status: "", done: false, running: false, step: 0 }), "Ready: press Play");
  assert.equal(statusLine({ driver_status: "", done: false, running: false, step: 5 }), "Paused");
  assert.equal(statusLine({ driver_status: "taking off", done: false, running: false, step: 0 }), "Ready: press Play");
  assert.equal(statusLine({ driver_status: "taking off", done: false, running: true, step: 0 }), "Taking off");
  assert.equal(statusLine({ driver_status: "", done: false, running: true, driver: "random" }), "Flying at random");
  assert.equal(statusLine({ driver_status: "", done: true }), "Finished. Press Restart.");
  assert.deepEqual(hudText({ hud: { altitude: 1.234, speed: 0.06, time: 12.04 } }), { altitude: "1.2 m", speed: "0.1 m/s", time: "12.0 s" });
});

test("the page has every element the Drone screen looks up, and the shell starts it", () => {
  const ids = [...view.matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]);
  assert.ok(ids.length >= 14);
  for (const id of ids) assert.ok(html.includes(`id="${id}"`), id);
  const shell = readFileSync(new URL("js/shell.js", STATIC), "utf8");
  assert.match(shell, /import \{ startDrone \} from "\.\/droneview\.js"/);
  assert.match(shell, /screen\("drone", startDrone\(doc, win\)\)/);
  assert.ok(!html.includes("Coming soon"));
});

test("keep trying on the drone: on for a trained model, off for the autopilot, next seed then play", () => {
  assert.equal(defaultOn("autopilot"), false);
  assert.equal(defaultOn("random"), false);
  assert.equal(defaultOn("model:npz:flyer"), true);
  const crashed = { done: true, running: false, step: 40, seed: 5, driver: "model:npz:flyer", hud: { collided_with: "floor", success: false } };
  let out = observe(newLoop(true), { ...crashed, done: false, running: true, step: 39 }, 0);
  out = observe(out.loop, crashed, 1000);
  assert.equal(out.action, null);
  assert.deepEqual(out.loop.tally, { success: 0, collision: 1, timeout: 0 });
  out = observe(out.loop, crashed, 1000 + RESTART_DELAY);
  assert.deepEqual(out.action, { type: "restart", seed: 6 });
  assert.equal(triesText(out.loop).attempt, "Attempt 2");
  assert.match(view, /import \{[^}]*observe[^}]*\} from "\.\/keeptrying\.js"/);
  assert.match(view, /cmd: "seed", seed \}\)\) && \(await control\(\{ cmd: "play" \}\)\)/);
  assert.ok(html.includes('id="drone-keep"') && html.includes('id="drone-tries"'));
});

test("a closed or reloaded page deletes its drone session", () => {
  assert.match(view, /addEventListener\("pagehide"[\s\S]{0,120}method: "DELETE", keepalive: true/);
});
