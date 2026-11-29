import test from "node:test";
import assert from "node:assert/strict";
import {
  THEME, RISK_SHAPES, riskGlyph, parseColor, over, luminance, contrastRatio, simulateCvd, textPairs, prefersReducedMotion,
} from "../../src/synthax/server/static/js/theme.js";

const close = (a, b, eps = 0.01) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

test("the contrast ratio follows WCAG 2", () => {
  close(contrastRatio("#000000", "#ffffff"), 21);
  close(contrastRatio("#ffffff", "#ffffff"), 1);
  close(contrastRatio("#777777", "#ffffff"), 4.48); // the classic just-failing grey
  assert.equal(contrastRatio("#123456", "#abcdef"), contrastRatio("#abcdef", "#123456"));
  close(luminance("#ffffff"), 1, 1e-9);
});

test("colours parse and composite", () => {
  assert.deepEqual(parseColor("#ff8000"), [255, 128, 0, 1]);
  assert.deepEqual(parseColor("rgba(8, 11, 17, 0.5)"), [8, 11, 17, 0.5]);
  assert.equal(over("rgba(0,0,0,0.5)", "#ffffff"), "#808080");
  assert.equal(over("#102030", "#ffffff"), "#102030");
  assert.throws(() => parseColor("red"), /not a colour/);
});

test("every text colour reaches 4.5:1 on its background", () => {
  const pairs = textPairs();
  assert.ok(pairs.length >= 7);
  for (const [name, fg, bg] of pairs) assert.ok(contrastRatio(fg, bg) >= 4.5, `${name}: ${contrastRatio(fg, bg).toFixed(2)}`);
});

test("translucent plates are checked over the lightest thing behind them", () => {
  const [, , bg] = textPairs().find(([n]) => n === "HUD text");
  assert.equal(bg, over(THEME.hud.panel, THEME.cars.ego.body));
});

test("risk colours stay apart for protan and deutan viewers", () => {
  for (const type of ["protanopia", "deuteranopia"]) {
    const sim = THEME.risk.map((c) => simulateCvd(c, type));
    for (let i = 0; i < 3; i++) for (let j = i + 1; j < 3; j++) {
      assert.ok(Math.hypot(...sim[i].map((v, k) => v - sim[j][k])) > 0.3, `${type}: risk ${i} and ${j}`);
    }
  }
  // Grey stays grey: the simulation keeps neutral colours.
  const g = simulateCvd("#808080", "deuteranopia");
  close(g[0], g[2], 0.01);
});

test("risk levels also differ in shape", () => {
  assert.equal(new Set(RISK_SHAPES).size, 3);
  assert.deepEqual([0, 1, 2].map((r) => riskGlyph(r, 0, 0, 5).length), [12, 3, 4]);
  for (const [x, y] of riskGlyph(1, 10, 20, 5)) close(Math.hypot(x - 10, y - 20), 5, 1e-9);
});

test("reduced motion comes from the media query", () => {
  const win = (matches) => ({ matchMedia: (q) => ({ matches: q === "(prefers-reduced-motion: reduce)" && matches }) });
  assert.equal(prefersReducedMotion(win(true)), true);
  assert.equal(prefersReducedMotion(win(false)), false);
  assert.equal(prefersReducedMotion({}), false);
  assert.equal(prefersReducedMotion(undefined), false);
});
