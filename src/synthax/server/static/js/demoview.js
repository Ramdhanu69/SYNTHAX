// The demo view in the page: a pseudo-3D chase view of the live session on #demo. DOM glue
// only; the picture comes from compose.js. app.js sends "synthax:scene" and
// "synthax:frame" window events and answers "synthax:ready" by sending the current ones.

import { THEME } from "./theme.js";
import { drawDemo, egoOf } from "./compose.js";
import { makeFollow, followStep } from "./camera.js";
import { makeMonitor, pixelRatio, fitCanvas } from "./renderer.js";
import { initialView, keyCommand, reduce, viewports } from "./viewmode.js";

export function startDemoView(doc, win) {
  const canvas = doc.getElementById("demo"), topDown = doc.getElementById("view"), kind = doc.getElementById("view-kind");
  const modeSelect = doc.getElementById("view-mode");
  const ctx = canvas.getContext("2d");
  const st = {
    scene: null, frame: null, follow: makeFollow(), monitor: makeMonitor(), view: initialView(modeSelect.value),
    visible: false, raf: 0, last: 0, drew: false, dirty: true,
  };

  // View commands change the view here; the rest go to app.js as "synthax:command".
  function command(cmd) {
    const out = reduce(st.view, cmd);
    st.view = out.state;
    modeSelect.value = st.view.mode;
    st.dirty = true;
    if (out.forward) win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command: out.forward } }));
  }

  function show(on) {
    st.visible = on;
    canvas.hidden = !on;
    topDown.hidden = on;
    st.dirty = true;
    win.dispatchEvent(new Event("resize")); // the top-down view refits when it comes back
    if (on && !st.raf) st.raf = win.requestAnimationFrame(tick);
  }

  function tick(now) {
    st.raf = 0;
    if (!st.visible) return;
    const dt = st.last ? Math.min(0.1, (now - st.last) / 1000) : 0;
    if (st.drew && dt > 0) st.monitor.sample(dt * 1000); // the interval between drawn frames
    st.last = now;
    st.drew = false;
    const ego = st.frame && egoOf(st.frame);
    if (st.scene && ego) {
      st.follow = followStep(st.follow, { pose: ego.pose, speed: st.frame.ego.speed, yaw_rate: st.frame.ego.yaw_rate }, dt);
      const moving = Math.hypot(st.follow.vx, st.follow.vy) + Math.abs(st.follow.vyaw) > 1e-3;
      const ratio = pixelRatio(win, st.monitor.tier);
      if (fitCanvas(canvas, ratio) || st.dirty || moving) {
        drawDemo(ctx, st.scene, st.frame, st.follow, viewports(st.view.mode, canvas.width, canvas.height), THEME, st.monitor.tier, ratio);
        st.dirty = false;
        st.drew = true;
      }
    }
    st.raf = win.requestAnimationFrame(tick);
  }

  win.addEventListener("synthax:scene", (e) => { st.scene = e.detail; st.follow = makeFollow(); st.dirty = true; });
  win.addEventListener("synthax:frame", (e) => { st.frame = e.detail; st.dirty = true; });
  kind.addEventListener("change", () => show(kind.value === "demo"));
  modeSelect.addEventListener("change", () => command("mode:" + modeSelect.value));
  doc.addEventListener("keydown", (ev) => {
    const t = ev.target, editable = t && (t.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName));
    const cmd = st.visible ? keyCommand(ev, editable) : null;
    if (!cmd) return;
    ev.preventDefault(); // Space and the arrows would scroll the page
    command(cmd);
  });
  doc.getElementById("build-mode").addEventListener("change", (e) => {
    if (e.target.checked && kind.value === "demo") { kind.value = "top"; show(false); }
  });
  show(kind.value === "demo");
  win.dispatchEvent(new Event("synthax:ready"));
  return st;
}

if (typeof document !== "undefined") startDemoView(document, window);
