// The demo view in the page: a pseudo-3D chase view of the live session on #demo, and
// replays of traces with a scrubber. DOM glue only; the picture comes from compose.js.
// app.js sends "synthax:scene", "synthax:frame" and "synthax:trace" window events and
// answers "synthax:ready" by sending the current scene and frame.

import { THEME, prefersReducedMotion } from "./theme.js";
import { cameraFor, drawDemo, egoOf } from "./compose.js";
import {
  makeFollow, followStep, makeFree, freeRotate, freeZoom, freePan, freeFollow, freeTarget, freeCamera, pickVehicle,
  startBlend, blendStep, blendCameras,
} from "./camera.js";
import { focal } from "./projection.js";
import { fitFixed, letterbox, loadQuality, makeAsphaltTile, makeQuality } from "./renderer.js";
import { CAMERAS, CAMERA_NAMES, initialView, keyCommand, reduce, viewports } from "./viewmode.js";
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
  const patterns = { asphalt: ctx.createPattern(makeAsphaltTile(doc), "repeat") }; // made once
  const st = {
    scene: null, frame: null, follow: makeFollow(), quality: makeQuality(loadQuality(win)), view: initialView(modeSelect.value),
    replay: null, demo: null, visible: false, active: false, raf: 0, last: 0, drew: false, dirty: true,
    free: null, blend: null, lastCam: null, drag: null,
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
    if (out.state.mode !== st.view.mode) {
      if (st.lastCam && !st.reduced) st.blend = startBlend(st.lastCam);
      if (out.state.mode === "free") st.free = makeFree(st.follow.x, st.follow.y, st.follow.yaw);
    }
    st.view = out.state;
    modeSelect.value = st.view.mode;
    showChooser();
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

  // The on-screen camera chooser (keys 1 to 4 do the same).
  const chooser = doc.getElementById("cam-chooser"), camHint = doc.getElementById("cam-hint");
  for (const [i, mode] of CAMERAS.entries()) {
    const b = doc.createElement("button");
    b.type = "button";
    b.dataset.mode = mode;
    b.textContent = CAMERA_NAMES[mode];
    b.title = `${CAMERA_NAMES[mode]} camera (key ${i + 1})`;
    b.addEventListener("click", () => command("mode:" + mode));
    chooser.insertBefore(b, camHint);
  }
  function showChooser() {
    chooser.hidden = !st.visible;
    for (const b of chooser.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.mode === st.view.mode));
    camHint.hidden = st.view.mode !== "free";
  }

  // Free camera: drag turns, wheel zooms, right- or Shift-drag pans, a click on a car follows
  // it and a double-click comes back to the ego.
  const backing = () => canvas.width / Math.max(1, canvas.clientWidth);
  const freeOn = () => st.view.mode === "free" && st.free;
  canvas.addEventListener("pointerdown", (ev) => {
    if (!freeOn()) return;
    st.drag = { x: ev.clientX, y: ev.clientY, pan: ev.button === 2 || ev.shiftKey, button: ev.button, moved: false };
    canvas.setPointerCapture(ev.pointerId);
  });
  canvas.addEventListener("pointermove", (ev) => {
    const d = st.drag;
    if (!d || !freeOn()) return;
    const dx = ev.clientX - d.x, dy = ev.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < 4) return;
    d.moved = true;
    d.x = ev.clientX;
    d.y = ev.clientY;
    const k = backing();
    st.free = d.pan && st.lastCam ? freePan(st.free, dx * k, dy * k, focal(st.lastCam)) : freeRotate(st.free, dx, dy);
    st.dirty = true;
  });
  canvas.addEventListener("pointerup", (ev) => {
    const d = st.drag, frame = st.replay ? st.replay.frames[st.replay.player.index] : st.frame;
    st.drag = null;
    if (!d || d.moved || d.button !== 0 || !freeOn() || !st.lastCam || !frame) return;
    const rect = canvas.getBoundingClientRect(), k = backing();
    const id = pickVehicle(st.lastCam, frame, (ev.clientX - rect.left) * k, (ev.clientY - rect.top) * k, 40 * k);
    if (id) { st.free = freeFollow(st.free, id); st.dirty = true; }
  });
  canvas.addEventListener("dblclick", () => { if (freeOn()) { st.free = freeFollow(st.free, "ego"); st.dirty = true; } });
  canvas.addEventListener("wheel", (ev) => {
    if (!freeOn()) return;
    ev.preventDefault();
    st.free = freeZoom(st.free, ev.deltaY);
    st.dirty = true;
  }, { passive: false });
  canvas.addEventListener("contextmenu", (ev) => { if (freeOn()) ev.preventDefault(); });

  function show(on) {
    st.visible = on;
    showChooser();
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
      const q = st.quality, resized = fitFixed(canvas, q.res);
      const vps = viewports(st.view.mode, canvas.width, canvas.height), vp = vps[0];
      let cam;
      if (vp.camera === "free" && st.free) {
        const [tx, ty] = freeTarget(st.free, frame);
        st.free = { ...st.free, tx, ty };
        cam = freeCamera(st.free, [tx, ty], vp.width, vp.height);
      } else {
        cam = cameraFor(vp.camera, st.follow, vp.width, vp.height, ego.pose);
      }
      if (st.blend) {
        st.blend = blendStep(st.blend, dt);
        if (st.blend) cam = blendCameras(st.blend.from, cam, st.blend.s);
      }
      vp.cam = st.lastCam = cam;
      const moving = Math.hypot(st.follow.vx, st.follow.vy) + Math.abs(st.follow.vyaw) > 1e-3 || st.blend !== null;
      if (resized || st.dirty || moving) {
        const shown = st.tries && !st.replay ? { ...frame, tries: st.tries } : frame; // Keep trying's lines for the HUD
        drawDemo(ctx, st.scene, shown, st.follow, vps, THEME, q.effects, canvas.width / Math.max(1, canvas.clientWidth), patterns);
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
  win.addEventListener("synthax:tries", (e) => { st.tries = e.detail; st.dirty = true; });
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
