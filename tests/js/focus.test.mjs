import test from "node:test";
import assert from "node:assert/strict";
import { contrastRatio } from "../../src/synthax/server/static/js/theme.js";
import { html, rules, vars } from "./cssrules.mjs";

const ring = rules.find((r) => r.selector === ":focus-visible");

test("keyboard focus draws a solid ring on everything, and the ring can be seen on both backgrounds", () => {
  assert.ok(ring, "a :focus-visible rule for every element");
  const [width, style, colour] = ring.declarations.outline.split(" ");
  assert.equal(style, "solid");
  assert.ok(parseFloat(width) >= 2, `ring width ${width}`);
  for (const surface of ["--bg", "--panel"]) {
    assert.ok(contrastRatio(colour, vars[surface]) >= 3, `ring against ${surface}: ${contrastRatio(colour, vars[surface]).toFixed(2)}`);
  }
  assert.ok(parseFloat(ring.declarations["outline-offset"]) >= 0, "the ring is not drawn inside the control");
});

test("no rule takes the ring away, except from headings that only the app focuses", () => {
  const removers = rules.filter(({ declarations: d }) => /^(none|0|transparent)\b/.test(d.outline || "") || d["outline-style"] === "none" || d["outline-width"] === "0" || d["outline-color"] === "transparent");
  assert.deepEqual(removers.map((r) => r.selector), ["h2:focus"]);
  assert.ok(!/style="[^"]*outline/.test(html), "no inline style touches an outline");
});

test("tab order is the page order: no positive tabindex, and only headings are focused by script alone", () => {
  const tabindexes = [...html.matchAll(/<(\w+)[^>]*\btabindex="(-?\d+)"/g)].map((m) => [m[1], Number(m[2])]);
  assert.ok(tabindexes.length >= 6, "the screens' headings take focus when a screen opens");
  for (const [tag, value] of tabindexes) {
    assert.ok(value <= 0, `tabindex ${value} on <${tag}> would jump the tab order`);
    if (value === -1) assert.equal(tag, "h2", "only a heading is focusable by script alone");
  }
});
