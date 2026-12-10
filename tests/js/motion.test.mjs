import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { STATIC, css, rules } from "./cssrules.mjs";
import { followStep, followTarget, makeFollow } from "../../src/synthax/server/static/js/camera.js";

const source = (file) => readFileSync(new URL(file, STATIC), "utf8");
const scripts = ["app.js", ...readdirSync(new URL("js/", STATIC)).filter((f) => f.endsWith(".js")).map((f) => `js/${f}`)];

// The rules inside @media (prefers-reduced-motion: reduce) blocks, as [selector, declarations text].
const reduced = [...css.matchAll(/@media \(prefers-reduced-motion: reduce\)\s*\{((?:[^{}]*\{[^{}]*\}\s*)*)\}/g)]
  .flatMap((m) => [...m[1].matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [selector.trim(), body]));

test("every CSS transition and animation is switched off under reduced motion", () => {
  const moving = rules.filter(({ declarations: d }) => ["transition", "animation"].some((k) => d[k] && d[k] !== "none"));
  assert.ok(moving.length >= 1, "the scan finds the tile's transition");
  for (const rule of moving) {
    const off = reduced.filter(([selector]) => selector === rule.selector).map(([, body]) => body).join(";");
    for (const key of ["transition", "animation"]) {
      if (rule.declarations[key]) assert.match(off, new RegExp(`${key}:\\s*none`), `${rule.selector} keeps its ${key} under reduced motion`);
    }
    if (/transform/.test(rule.declarations.transition || "")) {
      assert.ok(reduced.some(([selector, body]) => selector.startsWith(rule.selector) && /transform:\s*none/.test(body)), `${rule.selector} stops moving on hover`);
    }
  }
  assert.ok(!/scroll-behavior:\s*smooth/.test(css));
});

test("no script starts motion of its own: no Web Animations, smooth scrolling or inline transitions", () => {
  for (const file of scripts) {
    const text = source(file);
    assert.ok(!/\.animate\(/.test(text), `${file}: element.animate`);
    assert.ok(!/behavior:\s*"smooth"/.test(text), `${file}: smooth scrolling`);
    assert.ok(!/style\.(transition|animation)\b/.test(text), `${file}: an inline transition`);
  }
});

test("the camera glide, the blend between cameras and the rotor spin all ask for reduced motion", () => {
  const drone = source("js/droneview.js"), car = source("js/demoview.js"), page = source("js/standalone.js");
  assert.match(drone, /reduced = prefersReducedMotion\(win\)/);
  assert.match(drone, /reduced \? makeFollow\(\) : st\.follow/);
  assert.match(drone, /if \(frame\.running && !reduced\) st\.spin \+= dt/);
  assert.match(car, /st\.reduced = prefersReducedMotion\(win\)/);
  assert.match(car, /matchMedia\("\(prefers-reduced-motion: reduce\)"\)\.addEventListener\("change"/);
  assert.match(car, /st\.lastCam && !st\.reduced\) st\.blend/);
  assert.match(car, /st\.reduced \? makeFollow\(\) : st\.follow/);
  assert.match(page, /reduced: prefersReducedMotion\(win\)/);
  assert.match(page, /st\.reduced \? makeFollow\(\) : st\.follow/);
});

test("a camera with reduced motion sits on its target every frame, with no glide behind the car", () => {
  const ego = (x) => ({ pose: [x, 2, 0.3], speed: 5, yaw_rate: 0.1 });
  let glide = followStep(makeFollow(), ego(0), 1 / 30);
  for (let i = 1; i <= 10; i++) {
    const now = ego(0.2 * i);
    glide = followStep(glide, now, 1 / 30); // what the app does normally: it lags the target
    const still = followStep(makeFollow(), now, 1 / 30); // what it does with reduced motion: a fresh state each frame
    const target = followTarget(now.pose, now.speed, now.yaw_rate);
    assert.deepEqual([still.x, still.y, still.yaw], [target.x, target.y, target.yaw]);
    assert.ok(Math.abs(glide.x - target.x) > 1e-6, "the normal camera does lag, so the test tells the two apart");
  }
});
