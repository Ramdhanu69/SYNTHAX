// The demo view in the page: a pseudo-3D chase view of the live session on #demo, and
// replays of traces with a scrubber. DOM glue only; the picture comes from compose.js.
// app.js sends "synthax:scene", "synthax:frame" and "synthax:trace" window events and
// answers "synthax:ready" by sending the current scene and frame.

import { THEME, prefersReducedMotion } from "./theme.js";
import { drawDemo, egoOf } from "./compose.js";
import { makeFollow, followStep } from "./camera.js";
import { fitFixed, letterbox, loadQuality, makeQuality } from "./renderer.js";
import { initialView, keyCommand, reduce, viewports } from "./viewmode.js";
import { fileName, makeRecorder, recordingSupport, screenshot, downloadBlob } from "./recorder.js";
import { advancePlayer, extractMarkers, framesFromTrace, makePlayer, playerCommand, seek } from "./replay.js";
import { makeScrubber } from "./scrubber.js";
import { captionFor, demoStep, startDemo } from "./demo.js";
import { startDashboard } from "./dashboard.js";
import { startShell } from "./shell.js";

function setText(el, text) {
  if (el.textContent !== text) el.textContent = text;
}

function initCapture(doc, win, canvas, topDown) {
  const shot = doc.getElementById("shot"), record = doc.getElementById("record"), info = doc.getElementById("rec-info");
  const support = recordingSupport(win, canvas);
  if (!support.ok) {
    record.disabled = true;
    info.textContent = support.message;
  }
  shot.addEventListener("click", () => {
    const target = canvas.hidden ? topDown : canvas;
    screenshot(target, doc, win, fileName("synthax", new Date(), "png")).catch((e) => { info.textContent = e.message; });
  });
  let rec = null;
  record.addEventListener("click", () => {
    try {
      rec ??= makeRecorder(canvas, win, (blob) => {
        downloadBlob(doc, win, blob, fileName("synthax-demo", new Date(), "webm"));
        info.textContent = `saved a ${(blob.size / 1e6).toFixed(1)} MB WebM`;
      });
      if (rec.recording) rec.stop(); else { rec.start(); info.textContent = "recording the demo view"; }
      record.textContent = rec.recording ? "Stop" : "Record";
      record.classList.toggle("recording", rec.recording);
    } catch (e) {
      info.textContent = e.message;
    }
  });
}

export function startDemoView(doc, win) {
  const canvas = doc.getElementById("demo"), topDown = doc.getElementById("view"), kind = doc.getElementById("view-kind");
  const modeSelect = doc.getElementById("view-mode");
  const ctx = canvas.getContext("2d");
  const st = {
    scene: null, frame: null, follow: makeFollow(), quality: makeQuality(loadQuality(win)), view: initialView(modeSelect.value),
    replay: null, demo: null, visible: false, active: false, raf: 0, last: 0, drew: false, dirty: true,
  };
  const scrubber = makeScrubber(doc, (i) => { st.replay.player = seek(st.replay.player, i); st.dirty = true; }, replayCommand);
  const demoButton = doc.getElementById("demo-mode"), caption = doc.getElementById("caption"), info = doc.getElementById("rec-info");

  // Demo mode: demo.js decides; this applies its actions and shows the caption.
  function applyDemo({ state, action }) {
    st.demo = state;
    if (action && action.type === "load") {
      st.frame = null;
      win.dispatchEvent(new CustomEvent("synthax:load", { detail: action.request }));
    } else if (action && action.type === "play") {
      win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command: "play" } }));
    }
    const c = captionFor(state);
    setText(doc.getElementById("caption-title"), c.title);
    setText(doc.getElementById("caption-text"), c.caption);
    setText(doc.getElementById("caption-count"), c.counter);
    doc.getElementById("caption-progress").value = state.progress;
  }

  async function toggleDemo() {
    if (st.demo) {
      st.demo = null;
      caption.hidden = true;
      demoButton.textContent = "Start demo mode";
      return;
    }
    try {
      const resp = await win.fetch("/api/demo");
      const playlist = await resp.json();
      if (!resp.ok) throw new Error(playlist.error || "the demo playlist could not be read");
      if (st.replay) replayCommand("exit");
      if (kind.value !== "demo") { kind.value = "demo"; show(true); }
      applyDemo(startDemo(playlist.entries));
      caption.hidden = false;
      demoButton.textContent = "Stop demo mode";
    } catch (e) {
      info.textContent = e.message;
    }
  }

  function replayCommand(cmd) {
    if (cmd === "exit") {
      st.replay = null;
      scrubber.close();
    } else {
      st.replay.player = playerCommand(st.replay.player, cmd);
    }
    st.dirty = true;
  }

  function startReplay(trace) {
    if (!st.scene) return;
    const frames = framesFromTrace(trace, st.scene);
    const note = trace.scene !== st.scene.name ? ` · trace of ${trace.scene}` : "";
    st.replay = { frames, player: makePlayer(frames.length, trace.dt), note };
    st.follow = makeFollow();
    scrubber.open(frames.length, extractMarkers(trace));
    st.dirty = true;
  }

  // View commands change the view; in a replay the others drive it, else they go to app.js.
  function command(cmd) {
    const out = reduce(st.view, cmd);
    st.view = out.state;
    modeSelect.value = st.view.mode;
    st.dirty = true;
    if (!out.forward) return;
    if (st.replay) replayCommand(out.forward);
    else win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command: out.forward } }));
  }

  // The fixed-size backing store, letterboxed to 16:9 in the stage by its CSS size.
  function place() {
    const box = letterbox(canvas.parentElement.clientWidth, canvas.parentElement.clientHeight);
    canvas.style.width = Math.round(box.width) + "px";
    canvas.style.height = Math.round(box.height) + "px";
    st.dirty = true;
  }

  function show(on) {
    st.visible = on;
    if (on) place();
    canvas.hidden = !on;
    topDown.hidden = on;
    st.dirty = true;
    win.dispatchEvent(new Event("resize")); // the top-down view refits when it comes back
    if (on && st.active && !st.raf) st.raf = win.requestAnimationFrame(tick);
  }

  function tick(now) {
    st.raf = 0;
    if (!st.visible || !st.active) { st.last = 0; return; }
    const dt = st.last ? Math.min(0.1, (now - st.last) / 1000) : 0;
    if (st.drew && dt > 0) st.quality.sample(dt * 1000); // the interval between drawn frames
    st.last = now;
    st.drew = false;
    if (st.demo && !st.replay) applyDemo(demoStep(st.demo, st.frame, dt));
    if (st.replay) {
      const before = st.replay.player;
      st.replay.player = advancePlayer(before, dt);
      if (st.replay.player !== before) st.dirty = true;
    }
    const frame = st.replay ? st.replay.frames[st.replay.player.index] : st.frame;
    const ego = frame && egoOf(frame);
    if (st.scene && ego) {
      // With reduced motion the camera jumps to its place instead of gliding there.
      st.follow = followStep(st.reduced ? makeFollow() : st.follow, { pose: ego.pose, speed: frame.ego.speed, yaw_rate: frame.ego.yaw_rate }, dt);
      const moving = Math.hypot(st.follow.vx, st.follow.vy) + Math.abs(st.follow.vyaw) > 1e-3;
      const q = st.quality;
      if (fitFixed(canvas, q.res) || st.dirty || moving) {
        drawDemo(ctx, st.scene, frame, st.follow, viewports(st.view.mode, canvas.width, canvas.height), THEME, q.effects, canvas.width / Math.max(1, canvas.clientWidth));
        if (st.replay) scrubber.show(st.replay.player, frame, st.replay.note);
        st.dirty = false;
        st.drew = true;
      }
    }
    st.raf = win.requestAnimationFrame(tick);
  }

  win.addEventListener("synthax:scene", (e) => {
    st.scene = e.detail;
    st.follow = makeFollow();
    if (st.replay) replayCommand("exit");
    st.dirty = true;
  });
  win.addEventListener("synthax:frame", (e) => { st.frame = e.detail; st.dirty = true; });
  win.addEventListener("synthax:trace", (e) => startReplay(e.detail));
  win.addEventListener("synthax:quality", (e) => { st.quality = makeQuality(e.detail); st.dirty = true; });
  win.addEventListener("resize", () => { if (st.visible) place(); });
  // Draw only while the Car screen shows.
  win.addEventListener("synthax:screen", (e) => {
    st.active = e.detail === "car";
    if (!st.active) return;
    win.dispatchEvent(new Event("resize")); // both views measured nothing while hidden
    if (st.visible && !st.raf) st.raf = win.requestAnimationFrame(tick);
  });
  kind.addEventListener("change", () => show(kind.value === "demo"));
  modeSelect.addEventListener("change", () => command("mode:" + modeSelect.value));
  doc.addEventListener("keydown", (ev) => {
    const t = ev.target, editable = t && (t.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName));
    const cmd = st.visible && st.active ? keyCommand(ev, editable) : null;
    if (!cmd) return;
    ev.preventDefault(); // Space and the arrows would scroll the page
    command(cmd);
  });
  doc.getElementById("build-mode").addEventListener("change", (e) => {
    if (e.target.checked && kind.value === "demo") { kind.value = "top"; show(false); }
  });
  demoButton.addEventListener("click", toggleDemo);
  st.reduced = prefersReducedMotion(win);
  if (typeof win.matchMedia === "function") {
    win.matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", () => { st.reduced = prefersReducedMotion(win); st.dirty = true; });
  }
  initCapture(doc, win, canvas, topDown);
  show(kind.value === "demo");
  win.dispatchEvent(new Event("synthax:ready"));
  return st;
}

if (typeof document !== "undefined") {
  startDemoView(document, window);
  startDashboard(document, window);
  startShell(document, window);
}
