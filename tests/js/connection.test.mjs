import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LOST_AFTER, LOST_TEXT, lostText, streamEvent } from "../../src/synthax/server/static/js/connection.js";

const STATIC = new URL("../../src/synthax/server/static/", import.meta.url);
const app = readFileSync(new URL("app.js", STATIC), "utf8");
const shell = readFileSync(new URL("js/shell.js", STATIC), "utf8");

test("the shell listens for the stream's health", () => {
  const start = shell.slice(shell.indexOf("export function startShell"));
  assert.match(start, /initConnection\(doc, win\);/);
  assert.match(shell, /addEventListener\("synthax:stream"/);
});

test("a failing stream is mentioned only after it has failed for a few seconds", () => {
  assert.ok(LOST_AFTER >= 3000);
  let since = streamEvent(null, false, 1000);
  assert.equal(since, 1000);
  since = streamEvent(since, false, 3500); // the browser's retries keep the first failure time
  assert.equal(since, 1000);
  assert.equal(lostText(since, 1000 + LOST_AFTER - 1), null);
  assert.equal(lostText(since, 1000 + LOST_AFTER), LOST_TEXT);
  assert.equal(LOST_TEXT, "Connection lost, trying again");
});

test("a stream that opens again clears the failure", () => {
  assert.equal(streamEvent(1000, true, 9000), null);
  assert.equal(lostText(null, 1e9), null);
});

test("the live client reports its stream and replaces a session the browser gave up on", () => {
  assert.ok(!app.includes("stream interrupted"));
  assert.match(app, /new CustomEvent\("synthax:stream"/);
  assert.match(app, /EventSource\.CLOSED/);
  // the stream of a session being deleted closes before the DELETE, so its "end" is not shown
  const drop = app.slice(app.indexOf("async function dropSession"));
  assert.ok(drop.indexOf("state.stream.close()") < drop.indexOf('"DELETE"'));
});

test("the Car console asks for the live frame again once it listens, for a page opened on the Car screen", () => {
  const consoleCode = shell.slice(shell.indexOf("function initConsole"), shell.indexOf("function initConnection"));
  const listens = consoleCode.indexOf('addEventListener("synthax:frame"');
  const asks = consoleCode.indexOf('dispatchEvent(new Event("synthax:ready"))');
  assert.ok(listens > 0 && asks > listens);
  assert.match(app, /addEventListener\("synthax:ready"/);
});
