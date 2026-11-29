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
