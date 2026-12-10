import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { STATIC, html } from "./cssrules.mjs";

// A small tree of index.html: { tag, attrs, kids }, with text as plain strings.
const VOID = new Set(["input", "br", "img", "hr", "meta", "link", "source"]);
function parse(source) {
  const root = { tag: "#root", attrs: {}, kids: [] }, stack = [root];
  const clean = source.replace(/<!--[\s\S]*?-->/g, "").replace(/<(script|style)\b[\s\S]*?<\/\1>/g, "");
  for (const m of clean.matchAll(/<(\/?)([a-zA-Z][\w-]*)([^>]*)>|([^<]+)/g)) {
    if (m[4] !== undefined) { stack.at(-1).kids.push(m[4]); continue; }
    const [, closing, tag, rest] = m, name = tag.toLowerCase();
    if (closing) { while (stack.length > 1 && stack.pop().tag !== name); continue; }
    const attrs = Object.fromEntries([...rest.matchAll(/([\w-]+)(?:="([^"]*)")?/g)].map((a) => [a[1], a[2] ?? ""]));
    const el = { tag: name, attrs, kids: [] };
    stack.at(-1).kids.push(el);
    if (!VOID.has(name) && !rest.trimEnd().endsWith("/")) stack.push(el);
  }
  return root;
}
const all = (node, out = []) => {
  for (const k of node.kids) if (typeof k !== "string") { out.push(k); all(k, out); }
  return out;
};
const text = (node) => node.kids.map((k) => (typeof k === "string" ? k : text(k))).join(" ").replace(/\s+/g, " ").trim();
const named = (attrs) => Boolean(attrs["aria-label"]?.trim() || attrs["aria-labelledby"]);

const page = parse(html), elements = all(page);
const describe = (el) => `<${el.tag}${el.attrs.id ? ` id="${el.attrs.id}"` : ""}> ${text(el).slice(0, 30)}`;
const LABELABLE = new Set(["input", "select", "textarea", "button", "meter", "output", "progress"]);

test("every button and link says what it does", () => {
  const unnamed = elements.filter((e) => (e.tag === "button" || (e.tag === "a" && "href" in e.attrs)) && !named(e.attrs) && !/[A-Za-z0-9]/.test(text(e)));
  assert.deepEqual(unnamed.map(describe), []);
  assert.ok(elements.filter((e) => e.tag === "button").length > 40, "the scan found the page's buttons");
});

test("every field has a label of its own, not just a label around its neighbour", () => {
  const forIds = new Set(elements.filter((e) => e.tag === "label" && e.attrs.for).map((e) => e.attrs.for));
  const firstInLabel = new Set();
  for (const label of elements.filter((e) => e.tag === "label")) {
    const first = all(label).find((e) => LABELABLE.has(e.tag));
    if (first && text(label)) firstInLabel.add(first);
  }
  const fields = elements.filter((e) => ["input", "select", "textarea"].includes(e.tag) && !["hidden", "button", "submit"].includes(e.attrs.type));
  const unlabelled = fields.filter((e) => !named(e.attrs) && !forIds.has(e.attrs.id) && !firstInLabel.has(e));
  assert.deepEqual(unlabelled.map(describe), []);
  assert.ok(fields.length > 30, "the scan found the page's fields");
});

test("every canvas has a label, unless it is only decoration", () => {
  const canvases = elements.filter((e) => e.tag === "canvas");
  const unlabelled = canvases.filter((e) => !named(e.attrs) && e.attrs["aria-hidden"] !== "true");
  assert.deepEqual(unlabelled.map((e) => e.attrs.id || e.attrs.class), []);
  assert.ok(canvases.length >= 10);
});

test("every dialog has a name", () => {
  const dialogs = elements.filter((e) => e.tag === "dialog");
  assert.ok(dialogs.length >= 2);
  assert.deepEqual(dialogs.filter((e) => !named(e.attrs)).map((e) => e.attrs.id), []);
  for (const d of dialogs) assert.ok(elements.some((e) => e.attrs.id === d.attrs["aria-labelledby"]), `${d.attrs.id} names itself with a heading that exists`);
});

test("buttons made by script say which thing they act on", () => {
  const models = readFileSync(new URL("js/dashboard.js", STATIC), "utf8");
  assert.match(models, /go\.setAttribute\("aria-label", `Drive with \$\{modelLabel\(m\)\}`\)/);
  const shell = readFileSync(new URL("js/shell.js", STATIC), "utf8");
  assert.match(shell, /remove\.setAttribute\("aria-label", `Remove \$\{b\.id\}`\)/);
});

test("tiles are links and cards are buttons, so the keyboard reaches and works them in page order", () => {
  const tiles = elements.filter((e) => (e.attrs.class || "").split(" ").includes("tile"));
  assert.equal(tiles.length, 3);
  for (const t of tiles) assert.ok(t.tag === "a" && t.attrs.href.startsWith("#/"), `${t.attrs.id} is a link to a screen`);
  assert.equal(elements.filter((e) => (e.attrs.class || "").split(" ").includes("card")).filter((e) => e.tag !== "button").length, 0);

  const sources = ["js/shell.js", "js/trainview.js", "js/droneview.js", "js/editorview.js"].map((f) => [f, readFileSync(new URL(f, STATIC), "utf8")]);
  let cards = 0;
  for (const [file, source] of sources) {
    for (const m of source.matchAll(/(\w+)\.className = "card"/g)) {
      cards++;
      assert.match(source, new RegExp(`\\b${m[1]} = doc\\.createElement\\("button"\\)`), `${file}: the card ${m[1]} is a button`);
    }
  }
  assert.equal(cards, 4, "the four places that make cards");
});
