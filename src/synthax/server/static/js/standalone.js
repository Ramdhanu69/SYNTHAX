// The exported replay page (python -m synthax.server export-html): plays the trace embedded
// in #synthax-trace over the scene in #synthax-scene, with the scrubber and the demo view's
// keys. DOM glue only, no network.

import { THEME, prefersReducedMotion } from "./theme.js";
import { drawDemo, egoOf } from "./compose.js";
import { makeFollow, followStep } from "./camera.js";
import { makeMonitor, pixelRatio, fitCanvas } from "./renderer.js";
import { initialView, keyCommand, reduce, viewports } from "./viewmode.js";
import { advancePlayer, extractMarkers, framesFromTrace, makePlayer, playerCommand, seek } from "./replay.js";
import { makeScrubber } from "./scrubber.js";

export function startStandalone(doc, win) {
  const trace = JSON.parse(doc.getElementById("synthax-trace").textContent);
  const scene = JSON.parse(doc.getElementById("synthax-scene").textContent);
  const canvas = doc.getElementById("demo"), ctx = canvas.getContext("2d");
  const frames = framesFromTrace(trace, scene);
  const st = {
    player: makePlayer(frames.length, trace.dt), view: initialView("chase"), follow: makeFollow(), monitor: makeMonitor(),
    reduced: prefersReducedMotion(win), last: 0, drew: false, dirty: true,
  };
  const scrubber = makeScrubber(doc, (i) => { st.player = seek(st.player, i); st.dirty = true; }, (cmd) => { st.player = playerCommand(st.player, cmd); st.dirty = true; });
  scrubber.open(frames.length, extractMarkers(trace));

  function tick(now) {
    const dt = st.last ? Math.min(0.1, (now - st.last) / 1000) : 0;
    if (st.drew && dt > 0) st.monitor.sample(dt * 1000);
    st.last = now;
    st.drew = false;
    const before = st.player;
    st.player = advancePlayer(before, dt);
    if (st.player !== before) st.dirty = true;
    const frame = frames[st.player.index], ego = egoOf(frame);
    if (ego) {
      st.follow = followStep(st.reduced ? makeFollow() : st.follow, { pose: ego.pose, speed: frame.ego.speed, yaw_rate: frame.ego.yaw_rate }, dt);
      const moving = Math.hypot(st.follow.vx, st.follow.vy) + Math.abs(st.follow.vyaw) > 1e-3;
      const ratio = pixelRatio(win, st.monitor.tier);
      if (fitCanvas(canvas, ratio) || st.dirty || moving) {
        drawDemo(ctx, scene, frame, st.follow, viewports(st.view.mode, canvas.width, canvas.height), THEME, st.monitor.tier, ratio);
        scrubber.show(st.player, frame, "");
        st.dirty = false;
        st.drew = true;
      }
    }
    win.requestAnimationFrame(tick);
  }

  doc.addEventListener("keydown", (ev) => {
    const t = ev.target, editable = t && (t.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName));
    const cmd = keyCommand(ev, editable);
    if (!cmd) return;
    ev.preventDefault();
    const out = reduce(st.view, cmd);
    st.view = out.state;
    if (out.forward) st.player = playerCommand(st.player, out.forward);
    st.dirty = true;
  });
  win.requestAnimationFrame(tick);
  return st;
}

if (typeof document !== "undefined" && document.getElementById("synthax-trace")) startStandalone(document, window);
