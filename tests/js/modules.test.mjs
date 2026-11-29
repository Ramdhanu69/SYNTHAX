import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const JS = new URL("../../src/synthax/server/static/js/", import.meta.url);
const STATIC = new URL("../", JS);
const NAMES = readdirSync(fileURLToPath(JS)).filter((n) => n.endsWith(".js")).sort();
const source = (n) => readFileSync(new URL(n, JS), "utf8");
const importsOf = (n) => [...source(n).matchAll(/^import \{[^}]*\} from "\.\/([\w-]+\.js)";$/gm)].map((m) => m[1]);

test("every module imports in Node without a DOM and exports something", async () => {
  assert.ok(NAMES.includes("demoview.js") && NAMES.includes("standalone.js") && NAMES.includes("projection.js"));
  for (const name of NAMES) {
    const mod = await import(new URL(name, JS));
    assert.ok(Object.keys(mod).length > 0, name);
  }
});

test("every module is reached from one of the two pages' entry modules", () => {
  const seen = new Set();
  const visit = (n) => { if (!seen.has(n)) { seen.add(n); importsOf(n).forEach(visit); } };
  visit("demoview.js");
  visit("standalone.js");
  assert.deepEqual(NAMES.filter((n) => !seen.has(n)), []);
});

test("the live page has every element the demo view looks up", () => {
  const html = readFileSync(new URL("index.html", STATIC), "utf8");
  const ids = new Set(["demoview.js", "scrubber.js"].flatMap((n) => [...source(n).matchAll(/getElementById\("([\w-]+)"\)/g)].map((m) => m[1])));
  assert.ok(ids.size >= 15);
  for (const id of ids) assert.ok(html.includes(`id="${id}"`), id);
});

test("the DOM modules start only where their page is", async () => {
  const { startDemoView } = await import(new URL("demoview.js", JS));
  const { startStandalone } = await import(new URL("standalone.js", JS));
  assert.equal(typeof startDemoView, "function");
  assert.equal(typeof startStandalone, "function");
  assert.match(source("standalone.js"), /getElementById\("synthax-trace"\)\) startStandalone/);
});
