import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  BANNER_MS, DRONE_DURATIONS, DRONE_SCENES, DRONE_TRAIN_SPEED, MAX_SEED, PHASE_TEXT, SPEEDS, driverOptions, droneTrainRequest,
  droneTrainView, hudText, isDroneModel, newRate, parseSeed, phaseLadder, rateStep, rateText, sessionRequest, speedLabel,
  statusLine, unlocked, watchChoices, watchDriver, watchView,
} from "../../src/synthax/server/static/js/droneconsole.js";
import { RESTART_DELAY, newLoop, observe, triesText } from "../../src/synthax/server/static/js/keeptrying.js";
import { estimateMinutes } from "../../src/synthax/server/static/js/training.js";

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
  assert.ok(html.includes("listed here once a drone training run has finished (Train a drone, below)"));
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
  assert.equal(options[1].label, "A trained model: flyer (reached phase d2)");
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
  assert.deepEqual(SPEEDS, [1, 4, 20]);
  assert.deepEqual(SPEEDS.map(speedLabel), ["Normal", "Fast", "Super fast"]);
});

test("the speed label shows the rate really achieved, measured from the frames of a flight", () => {
  const frame = (time, extra = {}) => ({ time, speed: 20, running: true, done: false, ...extra });
  let rate = newRate();
  assert.equal(rateText(rateStep(rate, frame(0), 0)), "Super fast");
  for (let i = 0; i <= 100; i++) rate = rateStep(rate, frame(i * 0.35), i * 50); // 7 s of flight per second
  assert.equal(rateText(rate), "Super fast (running at 7x)");
  assert.ok(rate.spans.length <= 41, `${rate.spans.length} spans in the window`);
  rate = rateStep(rate, frame(35.35, { done: true, running: false }), 5050); // the flight's last frame counts
  rate = rateStep(rate, frame(0, { running: false }), 9000); // the next attempt: the wait is not flying
  rate = rateStep(rate, frame(0), 9100);
  rate = rateStep(rate, frame(0.35), 9150);
  assert.equal(rateText(rate), "Super fast (running at 7x)");
  rate = rateStep(rate, frame(0.4, { speed: 1 }), 9200); // another speed is measured afresh
  assert.equal(rateText(rate), "Normal");
  for (let i = 1; i <= 20; i++) rate = rateStep(rate, frame(0.4 + i * 0.033, { speed: 1 }), 9200 + i * 33);
  assert.equal(rateText(rate), "Normal (running at 1x)");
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

test("keep trying on the drone: on for every pilot, next seed then play", () => {
  // The Car screen's per-driver default (defaultOn) is not used here: each new session or pilot starts with it on.
  assert.ok(!/defaultOn/.test(view));
  assert.match(view, /loop: newLoop\(true\)/);
  assert.match(view, /st\.loopDriver = frame\.driver;\s*st\.loop = newLoop\(true\);/);
  const arrived = { done: true, running: false, step: 80, seed: 9, driver: "autopilot", hud: { collided_with: null, success: true } };
  let first = observe(newLoop(true), { ...arrived, done: false, running: true, step: 79 }, 0);
  first = observe(first.loop, arrived, 0);
  assert.deepEqual(observe(first.loop, arrived, RESTART_DELAY).action, { type: "restart", seed: 10 });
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

test("train a drone: three lengths whose times follow the measured speed, and the request", () => {
  assert.deepEqual(DRONE_DURATIONS.map((d) => [d.title, d.text]), [
    ["Quick try", "About 10 minutes"], ["Proper", "About 1 hour"], ["Long", "A few hours"]]);
  const [quick, proper, long] = DRONE_DURATIONS.map((d) => estimateMinutes(d.steps, DRONE_TRAIN_SPEED));
  assert.ok(quick > 8 && quick < 12, String(quick));
  assert.ok(proper > 50 && proper < 70, String(proper));
  assert.ok(long > 120 && long < 300, String(long));
  assert.deepEqual(droneTrainRequest("proper"), { total_timesteps: 5_500_000 });
  assert.deepEqual(droneTrainRequest("nope"), { total_timesteps: 900_000 });
  assert.match(html, /<dialog id="drone-train-dialog"[\s\S]*?<h2 id="drone-train-dialog-title">Train a drone<\/h2>[\s\S]*?trial and error, in phases, starting from nothing[\s\S]*?How long\?[\s\S]*?estimates/);
});

const PHASES = ["a", "b", "c", "d1", "d2", "d3", "e", "f"];

test("train a drone: the phase ladder marks the current phase", () => {
  assert.deepEqual(phaseLadder({ phases: PHASES, stage: "d1" }).map((p) => p.state),
    ["done", "done", "done", "current", "todo", "todo", "todo", "todo"]);
  assert.deepEqual(phaseLadder({ phases: PHASES, stage: null }).map((p) => p.state), Array(8).fill("todo"));
  assert.deepEqual(phaseLadder({ run: null }), []);
});

test("train a drone: the block's words while it trains, stops and ends", () => {
  assert.deepEqual(droneTrainView({ run: null }), { show: false });
  const base = { run: "app-drone-1", phases: PHASES, series: [{}], stage: "c", stage_number: 3, stage_count: 8, stage_success: 0.42,
    episodes: 1234, eta_seconds: 600, model: null, reached: null, returncode: null };
  let v = droneTrainView({ ...base, running: true, stopping: false });
  assert.equal(v.line, "Training: phase c (3 of 8)");
  assert.deepEqual([v.success, v.attempts, v.eta, v.canStop], ["42%", "1,234", "about 10 min", true]);
  assert.equal(droneTrainView({ ...base, running: true, series: [] }).line, "Starting up: the first results come after a few thousand steps.");
  v = droneTrainView({ ...base, running: true, stopping: true });
  assert.equal(v.line, "Stopping: saving what it has learned");
  assert.deepEqual([v.eta, v.canStop], ["-", false]);
  v = droneTrainView({ ...base, running: false, stopping: false, returncode: 0, model: "npz:app-drone-1", reached: "d1" });
  assert.deepEqual([v.line, v.eta, v.canStop, v.running], ["Finished. Reached phase d1.", "-", false, false]);
  assert.match(droneTrainView({ ...base, running: false, returncode: 1 }).line, /ended with an error \(code 1\).*runs\/app-drone-1/);
});

test("watching a run: the learner leads Who flies?, and waiting says so", () => {
  assert.equal(watchDriver("app-drone-1"), "model:run:app-drone-1");
  assert.equal(watchDriver("app-drone-1", "run:app-drone-1/00_untrained"), "model:run:app-drone-1/00_untrained");
  const options = driverOptions([], { run: "app-drone-1", model: null, title: "newest model" });
  assert.deepEqual(options[0], { value: "model:run:app-drone-1", label: "The learner: newest model" });
  assert.equal(options[1].value, "autopilot");
  const waiting = { waiting: true, driver_status: "Learning from nothing: waiting for its first checkpoint", step: 0, running: false };
  assert.equal(statusLine(waiting), "Learning from nothing: waiting for its first checkpoint");
});

test("watching a run: the ladder lights the flown phase, the counts are the run's and the screen's", () => {
  const p = { run: "r", phases: PHASES, stage: "b", stage_number: 2, stage_success: 0.74, episodes: 1257 };
  const v = watchView(p, { stage: "a" }, { run: "r", model: null }, 3);
  assert.equal(v.phase, "Phase b: open space, far goal");
  assert.deepEqual([v.attempts, v.watching, v.success], ["Attempt 1,257", "Watching attempt 3", "Success in this phase 74%"]);
  assert.deepEqual(v.ladder.map((x) => x.state).slice(0, 3), ["done", "current", "todo"]);
  // A milestone flies its own phase's world.
  assert.equal(watchView(p, { stage: "d1" }, { run: "r", model: "run:r/02_stage_d1" }, 1).stage, "d1");
  const start = watchView({ run: "r", phases: PHASES, stage: null, stage_success: null, episodes: 0 }, null, { run: "r" }, 1);
  assert.deepEqual([start.stage, start.attempts, start.success], ["a", "Attempt 0", "Success in this phase -"]);
  assert.deepEqual(Object.keys(PHASE_TEXT), PHASES);
});

test("watching a run: a promotion unlocks a phase, once, and only for the same run", () => {
  const p = { run: "r", stage: "c", stage_number: 3 };
  assert.equal(unlocked({ run: "r", number: 2 }, p), "Phase c unlocked");
  assert.equal(unlocked({ run: "r", number: 3 }, p), "");
  assert.equal(unlocked({ run: "other", number: 1 }, p), "");
  assert.equal(unlocked({ run: "r", number: null }, p), "");
  assert.equal(unlocked(null, p), "");
  assert.equal(BANNER_MS, 2000);
});

test("watching a run: the Watch row offers the saved milestones as they exist, then Newest", () => {
  const m = (label, n) => ({ label, model: `run:r/0${n}_${label}` });
  assert.deepEqual(watchChoices({ run: null }), []);
  assert.deepEqual(watchChoices({ run: "r", milestones: [] }), [{ model: null, title: "Newest" }]);
  const choices = watchChoices({ run: "r", milestones: [m("untrained", 0), m("stage_b", 1), m("stage_d1", 2), m("final", 3)] });
  assert.deepEqual(choices.map((c) => c.title), ["Untrained", "Phase b", "Phase d1", "Newest"]);
  assert.equal(choices[1].model, "run:r/01_stage_b");
  assert.match(view, /watch\(p\.run, c\.model, c\.model \? c\.title : "newest model"\)/);
  assert.ok(html.includes('id="drone-milestones"'));
});

test("watching a run: Start training switches to it, and the page holds the ladder, banner and counts", () => {
  assert.match(view, /if \(st\.progress && st\.progress\.running\) await watch\(st\.progress\.run\)/);
  assert.match(view, /await newSession\(\);\s*control\(\{ cmd: "play" \}\);/);
  for (const id of ["drone-watch", "drone-ladder", "drone-phase-text", "drone-banner", "drone-learner-attempts", "drone-watching",
    "drone-phase-success"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.match(html, /Watching the learner/);
  assert.match(html, /flies a saved copy of the learner, with the same trial and error it practises with/);
  assert.match(html, /"Attempt" counts the learner's own training attempts, made in the background at full speed/);
});

test("train a drone: the screen starts a run, polls it, stops it through the STOP route and then lists the new model", () => {
  for (const id of ["drone-train-open", "drone-train", "drone-phases", "drone-train-line", "drone-train-success", "drone-train-attempts",
    "drone-train-eta", "drone-train-stop", "drone-train-durations", "drone-train-dialog-info", "drone-train-cancel", "drone-train-start"]) {
    assert.ok(html.includes(`id="${id}"`), id);
  }
  assert.match(view, /"POST", "\/api\/train\/drone\/start", droneTrainRequest\(st\.duration\)/);
  assert.match(view, /"GET", "\/api\/train\/drone\/progress"/);
  assert.match(view, /"POST", "\/api\/train\/stop"/);
  // A run this page saw training that has ended with a model: reload Who flies? and leave the pilot
  // alone (a run stopped after a minute exports a model that sits on the floor).
  assert.match(view, /p\.run === st\.trainRun && p\.model && st\.adopted !== p\.run\) adopt\(p\)/);
  const adopt = view.slice(view.indexOf("async function adopt"), view.indexOf("function showTraining"));
  assert.match(adopt, /await loadModels\(\);/);
  assert.ok(!/st\.driver\s*=|cmd: "driver"/.test(adopt));
});
