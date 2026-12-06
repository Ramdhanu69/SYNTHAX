import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const JS = new URL("js/", STATIC);
const html = readFileSync(new URL("index.html", STATIC), "utf8");
const source = (n) => readFileSync(new URL(n, JS), "utf8");
const importsOf = (n) => [...source(n).matchAll(/^import \{[^}]*\} from "\.\/([\w-]+\.js)";$/gm)].map((m) => m[1]);
const NEW = ["dashboard.js", "models.js", "evalpanel.js", "compare.js", "episodes.js"];

function reachedFromPage() {
  const entries = [...html.matchAll(/<script type="module" src="\/static\/js\/([\w-]+\.js)"><\/script>/g)].map((m) => m[1]);
  const seen = new Set();
  const visit = (n) => { if (!seen.has(n)) { seen.add(n); importsOf(n).forEach(visit); } };
  entries.forEach(visit);
  return { entries, seen };
}

test("the page's module script reaches every model-panel module", () => {
  const { entries, seen } = reachedFromPage();
  assert.deepEqual(entries, ["demoview.js"]);
  for (const name of NEW) assert.ok(seen.has(name), name);
});

test("every module the page reaches imports in Node without errors", async () => {
  for (const name of reachedFromPage().seen) {
    const mod = await import(new URL(name, JS));
    assert.ok(Object.keys(mod).length > 0, name);
  }
});

test("the page has every element the panels look up", () => {
  const ids = [...source("dashboard.js").matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]);
  const dynamic = [...source("dashboard.js").matchAll(/\$\("([\w-]+-)" \+ s\)/g)].flatMap((m) => [m[1] + "a", m[1] + "b"]);
  assert.ok(ids.length >= 30);
  for (const id of [...ids, ...dynamic]) assert.ok(html.includes(`id="${id}"`), id);
});

test("the dashboard starts once the demo view has", () => {
  assert.match(source("demoview.js"), /startDemoView\(document, window\);\n\s+startDashboard\(document, window\);/);
});

test("the app shell's modules are reached from the page and start after the dashboard", () => {
  const { seen } = reachedFromPage();
  for (const name of ["shell.js", "router.js", "home.js", "carconsole.js", "look.js"]) assert.ok(seen.has(name), name);
  assert.match(source("demoview.js"), /startDashboard\(document, window\);\n\s+startShell\(document, window\);/);
});

test("every screen, the camera chooser and the settings dialog are in the page", () => {
  for (const id of ["screen-home", "screen-car", "screen-drone", "screen-custom", "cam-chooser", "cam-hint", "settings", "console", "advanced"]) {
    assert.ok(html.includes(`id="${id}"`), id);
  }
  assert.match(html, /<title>SYNTHAX<\/title>/);
  assert.ok(!/ style="/.test(html), "no inline styles: the page's CSP allows only the style sheet");
});

test("the page reaches the map editor's modules and has every element the shell looks up", () => {
  const { seen } = reachedFromPage();
  for (const name of ["editor.js", "editorview.js", "presets.js"]) assert.ok(seen.has(name), name);
  const ids = new Set([...source("shell.js").matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]));
  for (const id of ["bot-driver", "bot-add", "bot-list", "back-editor"]) assert.ok(ids.has(id), id);
  for (const id of ids) assert.ok(html.includes(`id="${id}"`), id);
});

test("the training screens: modules reached, every element looked up in the page, screens registered", () => {
  const { seen } = reachedFromPage();
  for (const name of ["trainview.js", "training.js", "journey.js"]) assert.ok(seen.has(name), name);
  const ids = new Set([...source("trainview.js").matchAll(/\$\("([\w-]+)"\)/g)].map((m) => m[1]));
  for (const id of ["train-dialog", "train-durations", "train-curve", "train-stop", "train-watch", "journey-play", "journey-report", "compare"]) {
    assert.ok(ids.has(id), id);
  }
  for (const id of [...ids, "screen-train", "screen-journey", "compare-caption", "c-train", "editor-train", "train-journey"]) {
    assert.ok(html.includes(`id="${id}"`), id);
  }
  assert.match(source("shell.js"), /screen\("train", training\.train\);\s+screen\("journey", training\.journey\);/);
  assert.ok(source("dashboard.js").includes('"synthax:compare"') && source("dashboard.js").includes('"synthax:compare-done"'));
  assert.ok(source("trainview.js").includes('"synthax:compare-done"') && source("trainview.js").includes('"synthax:train-open"'));
  for (const name of ["editorview.js", "shell.js"]) assert.ok(source(name).includes('"synthax:train-open"'), name);
  assert.match(source("shell.js"), /chooseSlot\(bots, i, pick\.value\)/, "blank bots get their choices in the Bots panel");
});
