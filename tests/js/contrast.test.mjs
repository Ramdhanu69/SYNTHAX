import test from "node:test";
import assert from "node:assert/strict";
import { rules, vars } from "./cssrules.mjs";
import { THEME, contrastRatio, over, parseColor } from "../../src/synthax/server/static/js/theme.js";
import { COLORS } from "../../src/synthax/server/static/js/editorview.js";

// Text on the page, read from style.css: every `color` is checked against the background of its own rule
// or, when the rule has none, against the surfaces text can sit on. The canvas theme's own text pairs
// (HUD, labels, tiles, training curve) are checked where they are defined: theme.test.mjs, home.test.mjs
// and training.test.mjs.
const NEEDED = 4.5;
const LIGHTEST = THEME.cars.ego.body; // the lightest scene colour a translucent plate can lie over

// The colour of a declaration with its variables filled in, or null for anything else: "none", a variable
// that script sets per tile (the tiles' pairs are tilePairs in home.test.mjs), a gradient.
const read = (value) => {
  const v = (value || "").replace(/var\((--[\w-]+)\)/g, (_, name) => vars[name]).trim();
  if (/^#[0-9a-f]{3}$/i.test(v)) return "#" + [...v.slice(1)].map((h) => h + h).join("");
  return /^(#[0-9a-f]{6}|rgba?\([\d.,\s]+\))$/i.test(v) ? v : null;
};
const solid = (c) => (parseColor(c)[3] < 1 ? over(c, LIGHTEST) : c);
const paint = (d) => d.background || d["background-color"];

const inert = (selector) => /:disabled|\[disabled\]/.test(selector); // WCAG leaves inactive controls out
const withText = rules.filter((r) => read(r.declarations.color) && !inert(r.selector));
// Plates that carry text over the scene (the captions, the scrub bar, the camera buttons and hints, the HUD);
// the page's other translucent fill, the dialog backdrop, has no text on it.
const plates = withText.map((r) => [r.selector.split(/[ .[:]/)[0], read(paint(r.declarations))]).filter(([, b]) => b && parseColor(b)[3] < 1).map(([id, b]) => [id, solid(b)]);
const SURFACES = [vars["--bg"], vars["--panel"]];

// A rule with its own background is checked on it. Text without one is checked on the page's surfaces, or,
// when its selector starts with a plate's (#caption-count in #caption), on that plate.
const pairs = withText.flatMap((r) => {
  const fg = read(r.declarations.color), own = read(paint(r.declarations));
  const on = plates.filter(([id]) => r.selector.startsWith(id)).map(([, b]) => b);
  return (own ? [solid(own)] : on.length ? on : SURFACES).map((bg) => [`${r.selector}: ${fg} on ${bg}`, fg, bg]);
});

// A state rule that only changes the fill ([aria-pressed="true"]) leaves the text the colour of its base rule.
const base = (selector) => selector.replace(/\[[^\]]*\]|:[\w-]+(\([^)]*\))?/g, "").trim();
const states = rules
  .filter((r) => read(paint(r.declarations)) && !read(r.declarations.color) && base(r.selector) !== r.selector && !inert(r.selector))
  .flatMap((r) => {
    const text = rules.find((b) => b.selector === base(r.selector) && read(b.declarations.color));
    if (!text) return [];
    const fg = read(text.declarations.color), bg = solid(read(paint(r.declarations)));
    return [[`${r.selector}: ${fg} on ${bg}`, fg, bg]];
  });

test("the page finds the text colours of the stylesheet", () => {
  assert.ok(withText.length >= 25, `${withText.length} rules set a text colour`);
  assert.equal(SURFACES.length, 2);
  assert.ok(plates.length >= 4, "the overlay plates over the scene");
  assert.ok(pairs.some(([label]) => label.startsWith("button.primary")), "a button with its own fill is among them");
  assert.ok(states.some(([label]) => label.startsWith("#cam-chooser button")), "a pressed camera button is among the state rules");
});

test("every text colour in style.css reads at 4.5 : 1 or better on what it is drawn on", () => {
  const failing = [...pairs, ...states].filter(([, fg, bg]) => contrastRatio(fg, bg) < NEEDED).map(([label, fg, bg]) => `${label} = ${contrastRatio(fg, bg).toFixed(2)}`);
  assert.deepEqual(failing, []);
});

test("text inherited by a pressed card and the page's own ink and muted text read on every surface", () => {
  const card = rules.find((r) => r.selector === '.card[aria-pressed="true"]');
  for (const bg of [...SURFACES, solid(read(paint(card.declarations)))]) {
    for (const name of ["--ink", "--muted"]) assert.ok(contrastRatio(vars[name], bg) >= NEEDED, `${name} on ${bg}: ${contrastRatio(vars[name], bg).toFixed(2)}`);
  }
});

test("the numbers on the editor's waypoints read on the waypoint's colour", () => {
  assert.ok(contrastRatio(COLORS.bg, COLORS.route) >= NEEDED, contrastRatio(COLORS.bg, COLORS.route).toFixed(2));
});
