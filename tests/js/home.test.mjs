import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fakeContext } from "./fakectx.mjs";
import {
  TILES, contrastFailures, drawIcon, tilePairs,
} from "../../src/synthax/server/static/js/home.js";
import { SCREEN_TITLES } from "../../src/synthax/server/static/js/shell.js";
import { contrastRatio } from "../../src/synthax/server/static/js/theme.js";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const html = readFileSync(new URL("index.html", STATIC), "utf8");
const shell = readFileSync(new URL("js/shell.js", STATIC), "utf8");

test("three tiles: Car bot, Drone bot and Custom, each a link to its screen", () => {
  assert.deepEqual(TILES.map((t) => t.route), ["#/car", "#/drone", "#/custom"]);
  for (const [id, title] of [["car", "Car bot"], ["drone", "Drone bot"], ["custom", "Custom"]]) {
    const m = new RegExp(`<a class="tile" id="tile-${id}" href="#/${id}">([\\s\\S]*?)</a>`).exec(html);
    assert.ok(m, id);
    assert.match(m[1], new RegExp(`<span class="tile-title">${title}</span>`));
    assert.match(m[1], /<canvas class="tile-icon"/);
    assert.equal(SCREEN_TITLES[id], title);
  }
  assert.ok(!/<img|url\(|@font-face|@import/.test(html + readFileSync(new URL("style.css", STATIC), "utf8")), "no images or fonts");
});

test("every tile colour passes the contrast check", () => {
  const pairs = tilePairs();
  assert.equal(pairs.length, 9);
  assert.deepEqual(contrastFailures(pairs), []);
  for (const [, fg, bg, min] of pairs) assert.ok(contrastRatio(fg, bg) >= min);
  assert.deepEqual(contrastFailures([["bad", "#777777", "#666666", 4.5]]).map(([l]) => l), ["bad"]);
});

test("each icon is drawn with paths in its own colour, inside its box", () => {
  for (const t of TILES) {
    const ctx = fakeContext();
    drawIcon(ctx, t.id, 96, t.accent, t.bg);
    assert.ok(ctx.calls.filter((c) => c[0] === "fill" || c[0] === "stroke").length >= 3, t.id);
    assert.deepEqual(ctx.calls.find((c) => c[0] === "scale").slice(1), [0.96, 0.96]);
    const pts = ctx.calls.filter((c) => c[0] === "moveTo" || c[0] === "lineTo" || c[0] === "arc");
    for (const c of pts) assert.ok(c[1] >= 0 && c[1] <= 100 && c[2] >= 0 && c[2] <= 100, `${t.id} ${c}`);
    assert.equal(ctx.calls[ctx.calls.length - 1][0], "restore");
  }
});

test("the page has every element the shell looks up, and the settings dialog", () => {
  const ids = [...shell.matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]);
  const prefixed = [...shell.matchAll(/\$\("([\w-]+-)" \+ (?:t\.id|name)\)/g)].map((m) => m[1]);
  assert.ok(ids.length >= 10);
  for (const id of ids) assert.ok(html.includes(`id="${id}"`), id);
  assert.deepEqual(prefixed.sort(), ["screen-", "tile-"]);
  for (const name of Object.keys(SCREEN_TITLES)) assert.ok(html.includes(`id="screen-${name}"`), name);
  assert.match(html, /<select id="quality">[\s\S]*value="auto"[\s\S]*value="high"[\s\S]*value="fast"/);
  assert.match(html, /<dialog id="settings"/);
});

test("a link styled as a button stays hidden while it has the hidden attribute", () => {
  const css = readFileSync(new URL("style.css", STATIC), "utf8");
  assert.match(html, /<a id="back-editor" class="button" href="#\/custom" hidden>/);
  assert.match(css, /a\.button \{ display: inline-block;/);
  assert.match(css, /a\.button\[hidden\] \{ display: none; \}/);
});
