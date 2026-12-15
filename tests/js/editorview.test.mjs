import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fakeContext } from "./fakectx.mjs";
import { FULL, LIMITS, addObstacle, addWaypoint, makeEditor, newMap, select, sizeNote } from "../../src/synthax/server/static/js/editor.js";
import {
  COLORS, TOOLS, dragShape, drawEditor, driverOptions, errorTargets, fitView, panBy, plainWhere, routeShown, selectionText, startEditor, toScreen,
  toWorld, zoomAt,
} from "../../src/synthax/server/static/js/editorview.js";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const html = readFileSync(new URL("index.html", STATIC), "utf8");
const source = readFileSync(new URL("js/editorview.js", STATIC), "utf8");
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

test("the fitted view shows the whole map, centred, with y up", () => {
  const v = fitView([10, 5], 1120, 620);
  const [l, t] = toScreen(v, 0, 5), [r, b] = toScreen(v, 10, 0);
  assert.ok(l > 0 && t > 0 && r < 1120 && b < 620);
  close((l + r) / 2, 560);
  close((t + b) / 2, 310);
  assert.ok(t < b, "y grows upwards");
  const [x, y] = toWorld(v, ...toScreen(v, 3.2, 1.7));
  close(x, 3.2);
  close(y, 1.7);
});

test("zoom keeps the point under the cursor and is bounded; pan moves the view", () => {
  const v = fitView([10, 5], 800, 400);
  const before = toWorld(v, 300, 120), z = zoomAt(v, 300, 120, 2);
  close(z.scale, v.scale * 2);
  const after = toWorld(z, 300, 120);
  close(after[0], before[0]);
  close(after[1], before[1]);
  assert.equal(zoomAt(v, 0, 0, 1e6).scale, 400);
  assert.equal(zoomAt(v, 0, 0, 1e-6).scale, 8);
  const p = panBy(v, 10, -5);
  assert.deepEqual(toScreen(p, 1, 1), [toScreen(v, 1, 1)[0] + 10, toScreen(v, 1, 1)[1] - 5]);
});

test("a drag draws a box over its rectangle and a wall along its longer side", () => {
  assert.deepEqual(dragShape("box", [1, 1], [3, 2]), { x: 2, y: 1.5, size: { w: 2, h: 1 } });
  assert.deepEqual(dragShape("wall", [1, 1], [5, 1.5]), { x: 3, y: 1.25, size: { w: 4, h: 0.2 } });
  assert.deepEqual(dragShape("wall", [1, 1], [1.5, 4]), { x: 1.25, y: 2.5, size: { w: 0.2, h: 3 } });
  assert.deepEqual(dragShape("box", [1, 1], [1.1, 1.05]), { x: 1, y: 1, size: { w: 1, h: 1 } }, "a click: default size");
  assert.deepEqual(dragShape("box", [1, 1], [3, 1.1]).size, { w: 2, h: 0.25 }, "never thinner than a grid step");
});

test("server errors point at the objects they are about", () => {
  const errors = [
    { where: "obstacles[2].w", message: "x" }, { where: "route[0]", message: "x" }, { where: "start", message: "x" },
    { where: "goal", message: "unreachable" }, { where: "size[0]", message: "x" }, { where: "bots[0].start", message: "x" },
  ];
  assert.deepEqual(errorTargets(errors), [
    { type: "obstacle", index: 2 }, { type: "waypoint", index: 0 }, { type: "start", index: 0 }, { type: "goal", index: 0 },
  ]);
  assert.deepEqual(errorTargets(undefined), []);
});

test("the selection is described in plain words", () => {
  const ed = makeEditor(newMap(10, 6));
  assert.equal(selectionText(ed), "Nothing selected");
  addObstacle(ed, "wall", 5, 3);
  assert.equal(selectionText(ed), "Wall 1: 2.00 x 0.20 m, turned 0°");
  addWaypoint(ed, 2, 2);
  assert.equal(selectionText(ed), "Waypoint 1 at 2.00, 2.00 m");
  select(ed, { type: "start", index: 0 });
  assert.equal(selectionText(ed), "Start at 1.00, 3.00 m, facing 0°");
  select(ed, { type: "goal", index: 0 });
  assert.equal(selectionText(ed), "Goal at 9.00, 3.00 m");
});

test("drawing shows obstacles in their kind's colour and marks errors and the selection", () => {
  const ed = makeEditor(newMap(10, 6));
  addObstacle(ed, "box", 3, 3);
  addObstacle(ed, "cone", 6, 3);
  addWaypoint(ed, 5, 4);
  ed.doc.bots.push({ start: [2, 1, 0], route: [[8, 1]] });
  const ctx = fakeContext(), v = fitView(ed.doc.size, 800, 500);
  drawEditor(ctx, ed, v, 800, 500, { errors: [{ where: "obstacles[0]", message: "x" }], ghost: { x: 1, y: 1, size: { w: 1, h: 1 } } });
  const fills = ctx.calls.filter((c) => c[0] === "set" && c[1] === "fillStyle").map((c) => c[2]);
  for (const color of [COLORS.bg, COLORS.block, COLORS.cone, COLORS.route, COLORS.car, COLORS.bot]) assert.ok(fills.includes(color), color);
  const strokes = ctx.calls.filter((c) => c[0] === "set" && c[1] === "strokeStyle").map((c) => c[2]);
  assert.ok(strokes.includes(COLORS.error), "the erroneous box is outlined in red");
  assert.ok(strokes.includes(COLORS.select), "the selected cone and the ghost are outlined");
  assert.ok(ctx.calls.some((c) => c[0] === "fillText" && c[1] === "1"), "waypoints are numbered");
});

test("the route shows only with the Route tool, a selected waypoint or an error on one", () => {
  assert.equal(routeShown("select", null, []), false);
  assert.equal(routeShown("box", { type: "obstacle", index: 0 }, [{ where: "goal", message: "x" }]), false);
  assert.equal(routeShown("route", null, []), true);
  assert.equal(routeShown("select", { type: "waypoint", index: 1 }, []), true);
  assert.equal(routeShown("select", null, [{ where: "route[2]", message: "x" }]), true);
  const ed = makeEditor(newMap(10, 6));
  addWaypoint(ed, 5, 4);
  const ctx = fakeContext(), v = fitView(ed.doc.size, 800, 500);
  drawEditor(ctx, ed, v, 800, 500, { showRoute: false });
  const styles = ctx.calls.filter((c) => c[0] === "set" && /Style$/.test(c[1])).map((c) => c[2]);
  assert.ok(!styles.includes(COLORS.route) && !ctx.calls.some((c) => c[0] === "fillText"), "no route, no numbers");
});

test("Train a bot is the main button, with a note that the bot is not told the route", () => {
  assert.match(html, /<button id="editor-test" class="secondary"[^>]*>Test it<\/button>/);
  assert.match(html, /<button id="editor-train" class="primary"[^>]*>Train a bot<\/button>\s*<p id="editor-train-note" class="hint">The bot is not told the route\. It only knows the start, the goal and the obstacles\.<\/p>/);
});

test("the toolbar has the listed tools with tooltips, and the page has every element the editor looks up", () => {
  assert.deepEqual(TOOLS.map((t) => t.label), ["Select", "Box", "Wall", "Cone", "Start", "Goal", "Route (optional, for the expert driver)"]);
  for (const t of TOOLS) assert.ok(t.tip.length > 10, t.id);
  const ids = [...source.matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]);
  assert.ok(ids.length >= 15);
  for (const id of ids) assert.ok(html.includes(`id="${id}"`), id);
  assert.match(source, /"synthax:adopt"/);
  assert.match(readFileSync(new URL("app.js", STATIC), "utf8"), /addEventListener\("synthax:adopt"/);
});

test("the driver choices: path follower, fitting loaded models, then random", () => {
  assert.deepEqual(driverOptions([]), [{ value: "path", label: "Path follower" }, { value: "random", label: "Random driver" }]);
  const models = [
    { id: "oracle", kind: "builtin", name: "oracle", compatible: true },
    { id: "npz:good", kind: "npz", name: "good", compatible: true },
    { id: "npz:wide", kind: "npz", name: "wide", compatible: false, reason: "obs 39" },
    { id: "npz:broken", kind: "npz", error: "bad file" },
  ];
  assert.deepEqual(driverOptions(models).map((o) => o.value), ["path", "model:npz:good", "random"]);
  assert.equal(driverOptions(models)[1].label, "Model: good");
});

test("the examples open in the editor as documents it can edit", async () => {
  const { PRESETS } = await import("../../src/synthax/server/static/js/presets.js");
  const { load } = await import("../../src/synthax/server/static/js/editor.js");
  assert.deepEqual(PRESETS.map((p) => p.id), ["course", "gap", "slalom"]);
  for (const p of PRESETS) {
    const ed = makeEditor(newMap());
    load(ed, p.doc);
    assert.deepEqual(ed.doc, p.doc, p.id);
    assert.ok(p.doc.route.length >= 2 && p.doc.obstacles.length >= 3, p.id);
  }
  assert.match(source, /PRESETS/);
});

test("map errors say where in plain words", () => {
  const cases = {
    "obstacles[2].w": "Object 3", "obstacles[0]": "Object 1", "route[0]": "Route point 1", "bots[1].route[0]": "Bot 2",
    "bots[0].start": "Bot 1", start: "The start", goal: "The goal", route: "The route", "size[1]": "The map size",
    size: "The map size", scene: "The map", document: "The map", name: "The name", "odd.path": "odd.path",
  };
  for (const [where, words] of Object.entries(cases)) assert.equal(plainWhere(where), words, where);
  assert.match(source, /plainWhere\(e\.where\)/);
  assert.ok(html.includes('id="editor-train"'));
});

// ------------------------------------------------------------- limits, through the real startEditor

// Just enough of a page for startEditor: elements made on demand that remember their listeners.
function fakePage() {
  const elements = new Map();
  const make = () => {
    const listeners = {};
    const el = {
      value: "", textContent: "", hidden: false, disabled: false, children: [], dataset: {}, style: {}, clientWidth: 1000, clientHeight: 600,
      width: 1000, height: 600, classes: new Set(),
      classList: { toggle: (name, on) => (on ? el.classes.add(name) : el.classes.delete(name)) },
      addEventListener: (type, fn) => (listeners[type] ||= []).push(fn),
      fire: (type, ev = {}) => (listeners[type] || []).forEach((fn) => fn({ preventDefault() {}, button: 0, pointerId: 1, ...ev })),
      setAttribute() {}, setPointerCapture() {}, getContext: () => fakeContext(),
      appendChild: (child) => el.children.push(child), append: (...kids) => el.children.push(...kids),
      getBoundingClientRect: () => ({ left: 0, top: 0, width: 1000, height: 600 }),
    };
    return el;
  };
  const docListeners = {};
  const doc = {
    activeElement: null, createElement: make, addEventListener: (type, fn) => (docListeners[type] ||= []).push(fn),
    getElementById: (id) => elements.get(id) ?? (elements.set(id, make()), elements.get(id)),
  };
  const win = { devicePixelRatio: 1, addEventListener() {}, fetch: async () => ({ ok: true, json: async () => ({ maps: [], models: [] }) }) };
  const $ = (id) => doc.getElementById(id);
  const editor = startEditor(doc, win);
  editor.enter();
  const view = fitView([12, 8], 1000, 600); // what the editor fits a new 12 x 8 map to
  return {
    $,
    tool: (id) => $("editor-tools").children.find((b) => b.dataset.tool === id).fire("click"),
    click(x, y) {
      const [px, py] = toScreen(view, x, y);
      $("editor-canvas").fire("pointerdown", { clientX: px, clientY: py });
      $("editor-canvas").fire("pointerup", { clientX: px, clientY: py });
    },
    drag(from, to) {
      const [ax, ay] = toScreen(view, ...from), [bx, by] = toScreen(view, ...to);
      $("editor-canvas").fire("pointerdown", { clientX: ax, clientY: ay });
      $("editor-canvas").fire("pointerup", { clientX: bx, clientY: by });
    },
    say: () => $("editor-info").textContent,
    key: (key, target = { tagName: "BODY", closest: () => null }) =>
      docListeners.keydown.forEach((fn) => fn({ key, target, ctrlKey: false, metaKey: false, shiftKey: false, preventDefault() {} })),
  };
}

test("a full map says so in plain words when another object is added, and stops saying it after the next edit", () => {
  const page = fakePage();
  page.tool("cone");
  for (let i = 0; i < LIMITS.maxObstacles; i++) page.click(2 + (i % 8), 1 + Math.floor(i / 8) * 0.5);
  assert.equal(page.say(), "");
  page.click(9, 6);
  assert.equal(page.say(), FULL.obstacles);
  assert.ok(page.$("editor-info").classes.has("error"));
  page.tool("wall");
  page.drag([3, 6], [6, 6]);
  assert.equal(page.say(), FULL.obstacles, "drawing a wall hits the same limit");
  page.tool("select");
  page.$("editor-delete").fire("click"); // the last cone placed is still selected
  assert.equal(page.say(), "", "the note goes with the next edit");
  page.tool("cone");
  page.click(9, 6);
  assert.equal(page.say(), "", "there is room again");
});

test("a full route says so when another waypoint is added", () => {
  const page = fakePage();
  page.tool("route");
  for (let i = 0; i < LIMITS.maxRoute; i++) page.click(0.5 + 0.5 * (i % 20), 0.5 + Math.floor(i / 20));
  assert.equal(page.say(), "");
  page.click(11, 7);
  assert.equal(page.say(), FULL.route);
});

test("a map size outside the limits is kept within them, and the editor says why", () => {
  const page = fakePage();
  page.$("editor-width").value = "45";
  page.$("editor-width").fire("change");
  assert.equal(page.say(), sizeNote(45, 8));
  assert.equal(page.$("editor-width").value, String(LIMITS.maxSize));
  page.$("editor-height").value = "2";
  page.$("editor-height").fire("change");
  assert.equal(page.say(), sizeNote(LIMITS.maxSize, 2));
  assert.equal(page.$("editor-height").value, String(LIMITS.minSize));
  page.$("editor-width").value = "20";
  page.$("editor-width").fire("change");
  assert.equal(page.say(), "", "a size within the limits says nothing");
});

test("the editor's keys leave the map alone while a dialog is open over it", () => {
  const page = fakePage();
  page.tool("cone");
  page.click(4, 3); // the new cone is selected
  page.tool("select");
  const selected = page.$("editor-selection").textContent;
  assert.notEqual(selected, "Nothing selected");
  const onDialogButton = { tagName: "BUTTON", closest: (selector) => (selector === "dialog" ? {} : null) };
  for (const key of ["Delete", "Backspace", "q", "e"]) page.key(key, onDialogButton);
  assert.equal(page.$("editor-selection").textContent, selected, "the dialog's keys did not touch the map");
  assert.equal(page.$("editor-undo").disabled, false);
  page.key("Delete");
  assert.equal(page.$("editor-selection").textContent, "Nothing selected", "the same key on the page itself still deletes");
});

test("the driver choices carry the map check: the model trained on this map first", () => {
  const home = "ab".repeat(32);
  const models = [
    { id: "npz:far", kind: "npz", name: "far", compatible: true, record: { map: "m.json", map_hash: "cd".repeat(32) } },
    { id: "npz:home", kind: "npz", name: "home", compatible: true, record: { map: "m.json", map_hash: home } },
  ];
  const options = driverOptions(models, { hash: home.slice(0, 16) });
  assert.deepEqual(options.map((o) => o.value), ["path", "model:npz:home", "model:npz:far", "random"]);
  assert.deepEqual(options.map((o) => o.match), [undefined, true, false, undefined]);
  assert.equal(options[1].label, "Model: home · trained on this map");
  assert.equal(options[2].label, "Model: far · trained on a different map");
});
