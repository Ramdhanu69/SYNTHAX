import test from "node:test";
import assert from "node:assert/strict";
import {
  recordingSupport, fileName, screenshot, makeRecorder, UNSUPPORTED, WEBM_TYPES, FPS,
} from "../../src/synthax/server/static/js/recorder.js";

function fakeBrowser(supported = WEBM_TYPES) {
  const log = [];
  class MediaRecorder {
    static isTypeSupported(t) { return supported.includes(t); }
    constructor(stream, opts) { this.stream = stream; this.opts = opts; log.push(["recorder", opts.mimeType]); }
    start(slice) { log.push(["start", slice]); this.ondataavailable({ data: { size: 3, part: 1 } }); this.ondataavailable({ data: { size: 0 } }); }
    stop() { log.push(["stop"]); this.ondataavailable({ data: { size: 2, part: 2 } }); this.onstop(); }
  }
  const win = {
    MediaRecorder,
    Blob: class { constructor(parts, opts) { this.parts = parts; this.type = opts.type; } },
    URL: { createObjectURL: () => "blob:x", revokeObjectURL: (u) => log.push(["revoke", u]) },
    setTimeout: (fn) => fn(),
  };
  const anchors = [];
  const doc = {
    createElement: () => { const a = { click: () => log.push(["click", a.download, a.href]), remove: () => {} }; anchors.push(a); return a; },
    body: { appendChild: () => {} },
  };
  const canvas = { captureStream: (fps) => ({ fps }), toBlob: (cb, type) => cb({ type }) };
  return { win, doc, canvas, log };
}

test("support needs MediaRecorder, canvas capture and a WebM type", () => {
  const b = fakeBrowser();
  assert.deepEqual(recordingSupport(b.win, b.canvas), { ok: true, mime: WEBM_TYPES[0], message: "" });
  assert.equal(recordingSupport(fakeBrowser(["video/webm"]).win, b.canvas).mime, "video/webm");
  assert.deepEqual(recordingSupport({}, b.canvas), { ok: false, mime: null, message: UNSUPPORTED });
  assert.equal(recordingSupport(b.win, {}).ok, false);
  assert.equal(recordingSupport(fakeBrowser(["video/mp4"]).win, b.canvas).message, UNSUPPORTED);
  assert.match(UNSUPPORTED, /not supported.*MediaRecorder.*WebM/);
});

test("file names carry the local date and time", () => {
  assert.equal(fileName("synthax-demo", new Date(2026, 10, 29, 9, 5, 7), "png"), "synthax-demo-20261129-090507.png");
});

test("a screenshot downloads the canvas as PNG", async () => {
  const b = fakeBrowser();
  const blob = await screenshot(b.canvas, b.doc, b.win, "shot.png");
  assert.equal(blob.type, "image/png");
  assert.deepEqual(b.log.find((e) => e[0] === "click"), ["click", "shot.png", "blob:x"]);
  assert.ok(b.log.some((e) => e[0] === "revoke"));
  await assert.rejects(screenshot({ toBlob: (cb) => cb(null) }, b.doc, b.win, "x.png"), /PNG/);
});

test("recording collects the WebM chunks between start and stop", () => {
  const b = fakeBrowser();
  let done = null;
  const rec = makeRecorder(b.canvas, b.win, (blob) => { done = blob; });
  assert.equal(rec.recording, false);
  rec.start();
  assert.equal(rec.recording, true);
  rec.start(); // a second start does nothing
  rec.stop();
  assert.equal(rec.recording, false);
  assert.equal(done.type, "video/webm");
  assert.deepEqual(done.parts.map((p) => p.part), [1, 2]);
  assert.deepEqual(b.log.filter((e) => e[0] === "recorder"), [["recorder", WEBM_TYPES[0]]]);
  assert.equal(FPS, 30);
  rec.stop(); // stopping twice is harmless
});

test("an unsupported browser gets the clear message", () => {
  const b = fakeBrowser([]);
  assert.throws(() => makeRecorder(b.canvas, b.win, () => {}), (e) => e.message === UNSUPPORTED);
});
