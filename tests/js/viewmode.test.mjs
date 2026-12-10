import test from "node:test";
import assert from "node:assert/strict";
import { MODES, keyCommand, initialView, reduce, viewports } from "../../src/synthax/server/static/js/viewmode.js";

const key = (k, mods = {}) => ({ key: k, ctrlKey: false, altKey: false, metaKey: false, ...mods });

test("shortcut keys map to commands", () => {
  assert.equal(keyCommand(key(" ")), "toggle-play");
  assert.equal(keyCommand(key("ArrowRight")), "step-forward");
  assert.equal(keyCommand(key("ArrowLeft")), "step-back");
  assert.equal(keyCommand(key("ArrowUp")), "faster");
  assert.equal(keyCommand(key("ArrowDown")), "slower");
  assert.equal(keyCommand(key("r")), "reset");
  assert.equal(keyCommand(key("R")), "reset");
  assert.equal(keyCommand(key("v")), "next-view");
  assert.equal(keyCommand(key("x")), null);
});

test("modified keys and typing in fields are not shortcuts", () => {
  assert.equal(keyCommand(key("r", { ctrlKey: true })), null); // Ctrl+R reloads the page
  assert.equal(keyCommand(key("v", { metaKey: true })), null);
  assert.equal(keyCommand(key(" ", { altKey: true })), null);
  assert.equal(keyCommand(key(" "), true), null);
});

test("V cycles chase, bird's-eye, split and back", () => {
  let s = initialView();
  const seen = [s.mode];
  for (let i = 0; i < 3; i++) {
    const out = reduce(s, "next-view");
    assert.equal(out.forward, null);
    s = out.state;
    seen.push(s.mode);
  }
  assert.deepEqual(seen, ["chase", "bird", "split", "chase"]);
  assert.deepEqual(MODES, ["chase", "bird", "split"]);
});

test("a mode can be picked directly; unknown modes fall back to chase", () => {
  assert.equal(reduce(initialView(), "mode:split").state.mode, "split");
  assert.equal(reduce(initialView("bird"), "mode:wide").state.mode, "chase");
  assert.equal(initialView("nope").mode, "chase");
});

test("session commands pass through unchanged", () => {
  const s = initialView("bird");
  for (const c of ["toggle-play", "step-forward", "step-back", "faster", "slower", "reset"]) {
    const out = reduce(s, c);
    assert.equal(out.state, s);
    assert.equal(out.forward, c);
  }
});

test("viewports tile the canvas and one carries the HUD", () => {
  for (const mode of MODES) {
    const vps = viewports(mode, 1000, 500);
    assert.equal(vps.reduce((sum, v) => sum + v.width, 0), 1000);
    assert.ok(vps.every((v) => v.height === 500 && v.y === 0));
    assert.equal(vps.filter((v) => v.hud).length, 1);
  }
  const [chase, bird] = viewports("split", 1000, 500);
  assert.deepEqual([chase.camera, chase.width, bird.camera, bird.x], ["chase", 620, "bird", 620]);
  assert.equal(viewports("bird", 10, 10)[0].camera, "bird");
});

test("keys 1 to 4 pick the chase, cockpit, bird's-eye and free cameras", async () => {
  const { CAMERAS } = await import("../../src/synthax/server/static/js/viewmode.js");
  assert.deepEqual(CAMERAS, ["chase", "cockpit", "bird", "free"]);
  let s = initialView();
  for (const [k, mode] of [["2", "cockpit"], ["4", "free"], ["3", "bird"], ["1", "chase"]]) {
    const out = reduce(s, keyCommand(key(k)));
    assert.equal(out.forward, null);
    assert.equal(out.state.mode, mode);
    s = out.state;
  }
  assert.equal(keyCommand(key("5")), null);
  assert.equal(keyCommand(key("2"), true), null, "typing a 2 in a field");
  assert.equal(reduce(initialView("free"), "next-view").state.mode, "chase", "V goes back into its cycle");
});

test("cockpit and free fill the view and carry the HUD", () => {
  for (const mode of ["cockpit", "free"]) {
    assert.deepEqual(viewports(mode, 1920, 1080), [{ x: 0, y: 0, width: 1920, height: 1080, camera: mode, hud: true }]);
  }
});

test("Space presses a focused button or link instead of playing, and a dialog keeps its keys to itself", () => {
  const at = (tagName, inDialog = false) => ({ tagName, closest: (selector) => (inDialog && selector === "dialog" ? {} : null) });
  const press = (k, target) => keyCommand({ ...key(k), target });
  assert.equal(press(" ", at("BUTTON")), null, "a card or a camera button");
  assert.equal(press(" ", at("A")), null);
  assert.equal(press(" ", at("SUMMARY")), null);
  assert.equal(press(" ", at("CANVAS")), "toggle-play");
  assert.equal(press(" ", at("BODY")), "toggle-play");
  assert.equal(press("r", at("BUTTON")), "reset", "the other shortcuts still work with a button focused");
  for (const k of [" ", "r", "ArrowRight", "2", "v"]) assert.equal(press(k, at("DIV", true)), null, `${k} inside a dialog`);
});
