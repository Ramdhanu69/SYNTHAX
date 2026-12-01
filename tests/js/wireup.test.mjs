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
