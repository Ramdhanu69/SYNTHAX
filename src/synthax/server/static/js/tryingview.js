// Keep trying's DOM glue: the switch in the Car console, the line under it and the timer for the end
// banner. The logic is keeptrying.js. When the loop restarts it sends the "attempt" command that app.js
// runs (the next seed, then play), and app.js answers "synthax:attempt-failed" if it could not. The HUD
// gets its two lines from "synthax:tries". Pause, Space and a new session reach it as events and frames.

import { defaultOn, failed, halt, newLoop, observe, setOn, triesText, trying } from "./keeptrying.js";

const TIMER_SLACK = 30; // ms: timers may fire a few ms early

export function startKeepTrying(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const st = { loop: newLoop(false), frame: null, driver: null, fresh: true, timer: 0 };

  function show() {
    const t = triesText(st.loop);
    $("c-keep").checked = st.loop.on;
    $("tries").hidden = !t;
    $("tries").textContent = t ? `${t.attempt} · ${t.tally}` : "";
    win.dispatchEvent(new CustomEvent("synthax:tries", { detail: t }));
  }

  function apply(out) {
    st.loop = out.loop;
    win.clearTimeout(st.timer);
    st.timer = out.wait === null ? 0 : win.setTimeout(() => apply(observe(st.loop, st.frame, Date.now())), out.wait + TIMER_SLACK);
    if (out.action) win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command: "attempt", seed: out.action.seed } }));
    show();
  }

  const stop = () => { st.loop = halt(st.loop); show(); };
  win.addEventListener("synthax:scene", () => { st.fresh = true; });
  win.addEventListener("synthax:frame", (e) => {
    const f = e.detail;
    st.frame = f;
    if (st.fresh || f.driver !== st.driver) { // a new session or another driver brings its own default
      st.fresh = false;
      st.driver = f.driver;
      st.loop = newLoop(defaultOn(f.driver));
    }
    apply(observe(st.loop, f, Date.now()));
  });
  win.addEventListener("synthax:command", (e) => {
    const c = e.detail.command, f = st.frame;
    // Space plays or pauses; while the banner waits for the next attempt, it stops that.
    if (c === "pause" || (c === "toggle-play" && f && (f.running || trying(st.loop) && st.loop.endedAt !== null))) stop();
  });
  win.addEventListener("synthax:attempt-failed", () => { st.loop = failed(st.loop); show(); });
  $("pause").addEventListener("click", stop); // the Advanced Pause button
  $("c-keep").addEventListener("change", () => {
    st.loop = setOn(st.loop, $("c-keep").checked);
    apply(st.frame ? observe(st.loop, st.frame, Date.now()) : { loop: st.loop, action: null, wait: null });
  });
  show();
  return { retrying: () => trying(st.loop) }; // for the status line's words after an attempt ends
}
