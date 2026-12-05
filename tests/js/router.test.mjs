import test from "node:test";
import assert from "node:assert/strict";
import { HOME, makeRouter, registerScreen, routeName, showRoute, startRouter } from "../../src/synthax/server/static/js/router.js";

// A window with a hash history: assigning the hash pushes, replace() swaps the top entry,
// back() pops; each change fires "hashchange" like a browser.
function fakeWindow(hash = "") {
  const history = [hash], listeners = [];
  const fire = () => listeners.forEach((f) => f());
  const location = {
    get hash() { return history[history.length - 1]; },
    set hash(h) { history.push(h.startsWith("#") ? h : "#" + h); fire(); },
    replace(h) { history[history.length - 1] = h; fire(); },
  };
  return {
    history, location,
    addEventListener: (type, f) => { if (type === "hashchange") listeners.push(f); },
    back() { history.pop(); fire(); },
  };
}

function appRouter(log) {
  const r = makeRouter();
  for (const name of ["home", "car", "drone", "custom"]) {
    registerScreen(r, name, { enter: () => log.push("enter " + name), leave: () => log.push("leave " + name) });
  }
  return r;
}

test("hashes name registered screens; anything else is home", () => {
  const names = ["home", "car", "drone", "custom"];
  assert.equal(routeName("#/car", names), "car");
  assert.equal(routeName("#/custom", names), "custom");
  for (const bad of ["", "#", "#/", "#/plane", "#car", "#/car/2", "#/CAR", "/car", "#/car?x=1", null]) {
    assert.equal(routeName(bad, names), HOME, String(bad));
  }
});

test("a screen is registered once", () => {
  const r = makeRouter();
  registerScreen(r, "home");
  assert.throws(() => registerScreen(r, "home"), /twice/);
});

test("showing a route leaves the old screen and enters the new one once", () => {
  const log = [], r = appRouter(log);
  assert.equal(showRoute(r, "#/car"), "car");
  assert.equal(showRoute(r, "#/car"), "car");
  showRoute(r, "#/drone");
  assert.deepEqual(log, ["enter car", "leave car", "enter drone"]);
});

test("starting on an unknown route goes home without a history entry", () => {
  const log = [], win = fakeWindow("#/nowhere"), r = appRouter(log);
  startRouter(r, win);
  assert.equal(r.current, "home");
  assert.deepEqual(win.history, ["#/home"]);
  assert.deepEqual(log, ["enter home"]);
});

test("following links and pressing Back walks the screens", () => {
  const log = [], win = fakeWindow(""), r = appRouter(log);
  startRouter(r, win);
  win.location.hash = "#/car";
  win.location.hash = "#/custom";
  assert.equal(r.current, "custom");
  win.back();
  assert.equal(r.current, "car");
  win.back();
  assert.equal(r.current, "home");
  assert.deepEqual(log, ["enter home", "leave home", "enter car", "leave car", "enter custom", "leave custom", "enter car", "leave car", "enter home"]);
});

test("later work can register a screen and reach it", () => {
  const win = fakeWindow("#/editor"), r = makeRouter(), seen = [];
  registerScreen(r, "home");
  registerScreen(r, "editor", { enter: () => seen.push("editor") });
  startRouter(r, win);
  assert.equal(r.current, "editor");
  assert.deepEqual(seen, ["editor"]);
});
