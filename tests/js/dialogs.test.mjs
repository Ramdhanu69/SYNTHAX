import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { STATIC, html } from "./cssrules.mjs";

// Escape closing a dialog and focus going back to the button that opened it are the browser's own
// behaviour for a modal <dialog>. They hold as long as every dialog is opened with showModal() and
// nothing in the app takes the keys or the focus away; this is checked on the real page by hand
// (Enter on the opener, Escape, then document.activeElement) and pinned down here.
const files = ["app.js", ...readdirSync(new URL("js/", STATIC)).filter((f) => f.endsWith(".js")).map((f) => `js/${f}`)];
const scripts = Object.fromEntries(files.map((f) => [f, readFileSync(new URL(f, STATIC), "utf8")]));
const all = Object.values(scripts).join("\n");
const dialogs = [...html.matchAll(/<dialog id="([\w-]+)"[^>]*>([\s\S]*?)<\/dialog>/g)].map((m) => ({ id: m[1], body: m[2] }));

test("there are three dialogs and each is opened as a modal", () => {
  assert.deepEqual(dialogs.map((d) => d.id), ["settings", "train-dialog", "drone-train-dialog"]);
  for (const { id } of dialogs) {
    const file = Object.keys(scripts).find((f) => scripts[f].includes(`$("${id}")`));
    assert.ok(file, `${id} is opened by a script`);
    assert.match(scripts[file], /\bdialog\.showModal\(\)/, `${file} opens ${id} with showModal`);
  }
  assert.ok(!/\bdialog\.show\(\)/.test(all), "a non-modal show() would not close on Escape or restore focus");
  assert.ok(!/<dialog[^>]*\bopen\b/.test(html), "no dialog starts open");
});

test("nothing takes Escape or the dialog's focus away", () => {
  assert.ok(!/["']Escape["']|["']Esc["']/.test(all), "no script handles Escape itself");
  assert.ok(!/addEventListener\("cancel"/.test(all), "no cancel handler can refuse the close");
  assert.ok(!/addEventListener\("close"/.test(all) || !/\.focus\(/.test(scripts["js/trainview.js"].split("addEventListener(\"close\"")[1] || ""), "no close handler moves focus elsewhere");
});

test("each dialog has a button inside it that closes it", () => {
  for (const { id, body } of dialogs) {
    const closers = [...body.matchAll(/<button[^>]*id="([\w-]+)"/g)].map((m) => m[1]).filter((b) => /close|cancel/.test(b));
    assert.ok(closers.length >= 1, `${id} has a Done or Cancel button`);
    for (const b of closers) assert.match(all, new RegExp(`\\$\\("${b}"\\)\\.addEventListener\\("click", \\(\\) => dialog\\.close\\(\\)\\)`), `${b} closes ${id}`);
  }
});

test("a key pressed inside a dialog is not a shortcut for the screen behind it", () => {
  assert.match(scripts["js/viewmode.js"], /closest\("dialog"\)/);
  assert.match(scripts["js/editorview.js"], /ev\.target\.closest\?\.\("dialog"\)/);
});
