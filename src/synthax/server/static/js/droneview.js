// The Drone screen (#/drone): its own drone session (POST /api/sessions with scene "drone"), the
// frame stream, the console, the pseudo-3D view (drone3d.js) with the four cameras, and Train a
// drone (its dialog, then the training block while it runs). DOM glue; the logic lives in
// droneconsole.js and drone3d.js. startDrone returns the screen's enter and leave.

import { DRONE_FREE_DIST, DRONE_LOOK, droneCamera, drawDroneView, newTrails, trailStep } from "./drone3d.js";
import {
  BANNER_MS, DRONE_DURATIONS, DRONE_SCENES, SPEEDS, driverOptions, droneTrainRequest, droneTrainView, hudText, parseSeed,
  newRate, rateStep, rateText, sessionRequest, speedLabel, statusLine, unlocked, watchChoices, watchDriver, watchView,
} from "./droneconsole.js";
import { followStep, freeRotate, freeZoom, makeFollow } from "./camera.js";
import { RESTART_DELAY, failed, halt, newLoop, observe, setOn, triesText, trying } from "./keeptrying.js";
import { CAMERAS, CAMERA_NAMES, keyCommand } from "./viewmode.js";
import { fitFixed, letterbox, loadQuality, makeQuality } from "./renderer.js";
import { prefersReducedMotion } from "./theme.js";

async function api(win, method, path, body) {
  const init = body === undefined ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const resp = await win.fetch(path, init);
  const data = await resp.json();
  if (resp.status === 403 && path.startsWith("/api/train")) throw new Error("Training is off in this window (the app was started with --no-train).");
  if (!resp.ok) throw Object.assign(new Error(data.error || `${method} ${path} failed`), { status: resp.status });
  return data;
}

export function startDrone(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const canvas = $("drone-view"), ctx = canvas.getContext("2d"), status = $("drone-status"), driverSelect = $("drone-driver");
  const st = {
    scene: DRONE_SCENES[0].id, seed: 0, driver: "autopilot", speed: 1, id: null, frame: null, source: null,
    active: false, raf: 0, last: 0, dirty: true, drew: false, follow: makeFollow(), mode: "chase", free: null, drag: null,
    quality: makeQuality(loadQuality(win)), spin: 0, busy: false,
    loop: newLoop(true), loopDriver: null, timer: 0, // Keep trying (keeptrying.js): on for every pilot here
    trails: newTrails(), // where the finished attempts flew (drone3d.js)
    rate: newRate(), // the playback rate really achieved
    duration: DRONE_DURATIONS[0].id, trainTimer: 0, trainRun: null, adopted: null, // Train a drone
    watch: null, progress: null, seen: null, ladderKey: "", choiceKey: "", bannerTimer: 0, bannerWaits: false, // watching a run
  };
  const TRAIN_POLL_MS = 1000;
  const TIMER_SLACK = 30; // ms: timers may fire a few ms early
  const MIN_RESTART_MS = 250;

  const say = (text) => { if (status.textContent !== text) status.textContent = text; };
  const showError = (e) => say(`Something went wrong: ${e.message}`);

  // ----------------------------------------------------------------- session
  function openStream() {
    closeStream();
    if (!st.id) return;
    st.source = new win.EventSource(`/api/sessions/${st.id}/stream`);
    st.source.addEventListener("frame", (ev) => show(JSON.parse(ev.data)));
    st.source.addEventListener("end", closeStream);
  }

  function closeStream() {
    if (st.source) st.source.close();
    st.source = null;
  }

  function show(frame) {
    st.frame = frame;
    st.dirty = true;
    if (frame.driver !== st.loopDriver) { // a new session or another pilot starts with Keep trying on
      st.loopDriver = frame.driver;
      st.loop = newLoop(true);
    }
    st.trails = trailStep(st.trails, frame);
    st.rate = rateStep(st.rate, frame, win.performance.now());
    $("drone-rate").textContent = rateText(st.rate);
    keepTrying(look(st.loop, frame));
    const hud = hudText(frame);
    $("drone-alt").textContent = hud.altitude;
    $("drone-speed").textContent = hud.speed;
    $("drone-time").textContent = hud.time;
    if (frame.waiting) banner(frame.driver_status);
    else if (st.bannerWaits) banner("");
    showWatch();
  }

  // ------------------------------------------------------- watch the learner
  // A banner over the view; one that waits for the first checkpoint stays until it comes.
  function banner(text, ms = 0) {
    win.clearTimeout(st.bannerTimer);
    st.bannerWaits = Boolean(text) && !ms;
    $("drone-banner").textContent = text;
    $("drone-banner").hidden = !text;
    if (ms) st.bannerTimer = win.setTimeout(() => banner(""), ms);
  }

  // The Watch row in the training block, rebuilt only when the run's saved models change.
  function showChoices(p) {
    const choices = watchChoices(p), key = `${p.run} ${choices.map((c) => c.model).join(" ")}`;
    if (key === st.choiceKey) return;
    st.choiceKey = key;
    $("drone-milestones").replaceChildren(...choices.map((c) => {
      const b = doc.createElement("button");
      b.type = "button";
      b.textContent = c.title;
      b.dataset.model = c.model || "";
      b.addEventListener("click", () => watch(p.run, c.model, c.model ? c.title : "newest model"));
      return b;
    }));
  }

  function showWatch() {
    const p = st.progress;
    for (const b of $("drone-milestones").children) {
      b.setAttribute("aria-pressed", String(Boolean(st.watch) && p.run === st.watch.run && (st.watch.model || "") === b.dataset.model));
    }
    const on = Boolean(st.watch && p && p.run === st.watch.run);
    $("drone-watch").hidden = !on;
    if (!on) return;
    const v = watchView(p, st.frame, st.watch, st.loop.attempt);
    if (st.ladderKey !== v.stage) {
      st.ladderKey = v.stage;
      $("drone-ladder").replaceChildren(...ladderItems(v.ladder));
    }
    $("drone-phase-text").textContent = v.phase;
    $("drone-learner-attempts").textContent = v.attempts;
    $("drone-watching").textContent = v.watching;
    $("drone-phase-success").textContent = v.success;
  }

  const ladderItems = (ladder) => ladder.map((ph) => {
    const li = doc.createElement("li");
    li.textContent = ph.name;
    li.className = ph.state;
    if (ph.state === "current") li.setAttribute("aria-current", "step");
    return li;
  });

  // The pilot becomes the run's newest model (or a milestone, `model`), in that phase's world, flying at once.
  async function watch(run, model = null, title = "newest model") {
    st.watch = { run, model, title };
    st.driver = watchDriver(run, model);
    await loadModels();
    await newSession();
    control({ cmd: "play" });
  }

  function unwatch() {
    st.watch = null;
    banner("");
    showWatch();
    loadModels();
  }

  // ------------------------------------------------------------ keep trying
  function showTries() {
    const t = triesText(st.loop);
    $("drone-keep").checked = st.loop.on;
    $("drone-tries").hidden = !t;
    $("drone-tries").textContent = t ? `${t.attempt} · ${t.tally}` : "";
    if (st.frame) say(statusLine(st.frame, trying(st.loop)));
  }

  // The end banner is shorter the faster the playback.
  const look = (loop, frame) => observe(loop, frame, Date.now(), Math.max(MIN_RESTART_MS, RESTART_DELAY / st.speed));

  function keepTrying(out) {
    st.loop = out.loop;
    win.clearTimeout(st.timer);
    st.timer = out.wait === null ? 0 : win.setTimeout(() => keepTrying(look(st.loop, st.frame)), out.wait + TIMER_SLACK);
    if (out.action) attempt(out.action.seed);
    showTries();
  }

  // The next attempt: the next seed (a new layout), then play. If it cannot start, the loop stops.
  async function attempt(seed) {
    st.seed = seed;
    $("drone-seed").value = String(seed);
    const started = (await control({ cmd: "seed", seed })) && (await control({ cmd: "play" }));
    if (!started) { st.loop = failed(st.loop); showTries(); }
  }

  const stopTrying = () => { st.loop = halt(st.loop); showTries(); };

  async function newSession() {
    if (st.busy) return;
    st.busy = true;
    say("Getting ready");
    try {
      const old = st.id;
      closeStream();
      st.id = null;
      if (old) await api(win, "DELETE", `/api/sessions/${old}`).catch(() => {});
      const body = await api(win, "POST", "/api/sessions", sessionRequest(st.scene, st.seed, st.driver));
      st.id = body.id;
      st.follow = makeFollow();
      st.free = null;
      show(body.frame);
      if (st.speed !== 1) await control({ cmd: "speed", value: st.speed });
      if (st.active) openStream();
    } catch (e) {
      showError(e);
    } finally {
      st.busy = false;
    }
  }

  // Sends one command; true when the server took it.
  async function control(command) {
    if (!st.id) return false;
    try {
      show((await api(win, "POST", `/api/sessions/${st.id}/control`, command)).frame);
      return true;
    } catch (e) {
      if (e.status === 404) { st.id = null; await newSession(); } else showError(e);
      return false;
    }
  }

  async function loadModels() {
    let models = [];
    try { models = (await api(win, "GET", "/api/models?scene=drone")).models; } catch (e) { showError(e); }
    driverSelect.replaceChildren(...driverOptions(models, st.watch).map((o) => {
      const opt = doc.createElement("option");
      opt.value = o.value;
      opt.textContent = o.label;
      opt.disabled = Boolean(o.disabled);
      return opt;
    }));
    driverSelect.value = [...driverSelect.options].some((o) => o.value === st.driver) ? st.driver : "autopilot";
  }

  // ----------------------------------------------------------- train a drone
  const dialog = $("drone-train-dialog");
  const dialogSay = (text) => { $("drone-train-dialog-info").textContent = text; };
  for (const d of DRONE_DURATIONS) {
    const b = doc.createElement("button"), title = doc.createElement("strong"), text = doc.createElement("span");
    b.type = "button";
    b.className = "card";
    b.dataset.id = d.id;
    title.textContent = d.title;
    text.textContent = d.text;
    b.append(title, text);
    b.addEventListener("click", () => { st.duration = d.id; pressDuration(); });
    $("drone-train-durations").appendChild(b);
  }
  function pressDuration() {
    for (const b of $("drone-train-durations").children) b.setAttribute("aria-pressed", String(b.dataset.id === st.duration));
  }
  $("drone-train-open").addEventListener("click", () => {
    dialogSay("");
    pressDuration();
    $("drone-train-start").disabled = false;
    dialog.showModal();
  });
  $("drone-train-cancel").addEventListener("click", () => dialog.close());
  $("drone-train-start").addEventListener("click", async () => {
    $("drone-train-start").disabled = true;
    try {
      dialogSay("Starting");
      await api(win, "POST", "/api/train/drone/start", droneTrainRequest(st.duration));
      dialog.close();
      await pollTraining();
      $("drone-train").scrollIntoView({ block: "nearest" }); // the panel scrolls; the block sits below the controls
      if (st.progress && st.progress.running) await watch(st.progress.run); // the screen watches the new learner at once
    } catch (e) {
      dialogSay(e.message);
      $("drone-train-start").disabled = false;
    }
  });
  $("drone-train-stop").addEventListener("click", async () => {
    $("drone-train-stop").disabled = true;
    try { await api(win, "POST", "/api/train/stop"); } catch (e) { showError(e); }
    pollTraining();
  });

  // When the run this page saw training has ended with a model, Who flies? lists it. The pilot is not
  // switched: a run stopped early exports a model that cannot take off yet.
  async function adopt(p) {
    st.adopted = p.run;
    await loadModels();
  }

  function showTraining(p) {
    const v = droneTrainView(p);
    $("drone-train").hidden = !v.show;
    if (!v.show) return;
    $("drone-phases").replaceChildren(...ladderItems(v.ladder));
    $("drone-train-line").textContent = v.line;
    $("drone-train-success").textContent = v.success;
    $("drone-train-attempts").textContent = v.attempts;
    $("drone-train-eta").textContent = v.eta;
    $("drone-train-stop").hidden = !v.running;
    $("drone-train-stop").disabled = !v.canStop;
    $("drone-train-open").disabled = v.running;
    showChoices(p);
  }

  async function pollTraining() {
    win.clearTimeout(st.trainTimer);
    st.trainTimer = 0;
    let p;
    try { p = await api(win, "GET", "/api/train/drone/progress"); } catch { return; } // training off: no block
    st.progress = p;
    showTraining(p);
    const promoted = unlocked(st.seen, p);
    st.seen = { run: p.run, number: p.stage_number };
    if (promoted && st.watch && st.watch.run === p.run) banner(promoted, BANNER_MS);
    showWatch();
    if (p.running) st.trainRun = p.run;
    else if (p.run === st.trainRun && p.model && st.adopted !== p.run) adopt(p);
    if (p.running && st.active) st.trainTimer = win.setTimeout(pollTraining, TRAIN_POLL_MS);
  }

  // ----------------------------------------------------------------- console
  for (const s of DRONE_SCENES) {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = "card";
    b.dataset.id = s.id;
    const title = doc.createElement("strong"), text = doc.createElement("span");
    title.textContent = s.title;
    text.textContent = s.text;
    b.append(title, text);
    b.addEventListener("click", () => {
      st.scene = s.id;
      pressScene();
      if (st.watch) { st.driver = "autopilot"; unwatch(); } // a watched run flies its phase's world, not a picked scene
      newSession();
    });
    $("drone-scenes").appendChild(b);
  }
  function pressScene() {
    for (const b of $("drone-scenes").children) b.setAttribute("aria-pressed", String(b.dataset.id === st.scene));
  }
  pressScene();

  for (const v of SPEEDS) {
    const opt = doc.createElement("option");
    opt.value = String(v);
    opt.textContent = speedLabel(v);
    $("drone-speed-pick").appendChild(opt);
  }
  $("drone-speed-pick").value = "1";
  const setSpeed = (v) => { st.speed = v; $("drone-speed-pick").value = String(v); control({ cmd: "speed", value: v }); };
  $("drone-speed-pick").addEventListener("change", (e) => setSpeed(Number(e.target.value)));
  driverSelect.addEventListener("change", () => {
    st.driver = driverSelect.value;
    if (st.watch) { unwatch(); newSession(); } else control({ cmd: "driver", name: st.driver });
  });
  $("drone-play").addEventListener("click", () => control({ cmd: "play" }));
  $("drone-pause").addEventListener("click", () => { stopTrying(); control({ cmd: "pause" }); });
  $("drone-keep").addEventListener("change", () => {
    st.loop = setOn(st.loop, $("drone-keep").checked);
    keepTrying(st.frame ? look(st.loop, st.frame) : { loop: st.loop, action: null, wait: null });
  });
  $("drone-restart").addEventListener("click", () => control({ cmd: "reset" }));
  $("drone-seed").value = String(st.seed);
  $("drone-seed-go").addEventListener("click", () => {
    const seed = parseSeed($("drone-seed").value);
    if (seed === null) { say("The seed must be a whole number from 0 to 2147483647"); return; }
    st.seed = seed;
    newSession();
  });

  // ----------------------------------------------------------------- cameras
  const chooser = $("drone-cams");
  for (const [i, mode] of CAMERAS.entries()) {
    const b = doc.createElement("button");
    b.type = "button";
    b.dataset.mode = mode;
    b.textContent = CAMERA_NAMES[mode];
    b.title = `${CAMERA_NAMES[mode]} camera (key ${i + 1})`;
    b.addEventListener("click", () => setMode(mode));
    chooser.appendChild(b);
  }
  function setMode(mode) {
    st.mode = mode;
    for (const b of chooser.children) b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
    $("drone-cam-hint").hidden = mode !== "free";
    st.dirty = true;
  }
  setMode("chase");

  const freeOn = () => st.mode === "free" && st.free;
  canvas.addEventListener("pointerdown", (ev) => {
    if (!freeOn()) return;
    st.drag = { x: ev.clientX, y: ev.clientY };
    canvas.setPointerCapture(ev.pointerId);
  });
  canvas.addEventListener("pointermove", (ev) => {
    if (!st.drag || !freeOn()) return;
    st.free = freeRotate(st.free, ev.clientX - st.drag.x, ev.clientY - st.drag.y);
    st.drag = { x: ev.clientX, y: ev.clientY };
    st.dirty = true;
  });
  canvas.addEventListener("pointerup", () => { st.drag = null; });
  canvas.addEventListener("wheel", (ev) => {
    if (!freeOn()) return;
    ev.preventDefault();
    st.free = freeZoom(st.free, ev.deltaY);
    st.dirty = true;
  }, { passive: false });

  doc.addEventListener("keydown", (ev) => {
    const t = ev.target, editable = t && (t.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName));
    const cmd = st.active ? keyCommand(ev, editable) : null;
    if (!cmd) return;
    ev.preventDefault();
    if (cmd.startsWith("mode:")) setMode(cmd.slice(5));
    else if (cmd === "toggle-play") {
      // Space pauses; while the end banner waits for the next attempt, it stops that too.
      const f = st.frame;
      if (f && (f.running || trying(st.loop) && st.loop.endedAt !== null)) stopTrying();
      control({ cmd: f && f.running ? "pause" : "play" });
    }
    else if (cmd === "reset") control({ cmd: "reset" });
    else if (cmd === "step-forward") control({ cmd: "step", n: 1 });
    else if (cmd === "faster" || cmd === "slower") {
      const i = SPEEDS.indexOf(st.speed) + (cmd === "faster" ? 1 : -1);
      if (i >= 0 && i < SPEEDS.length) setSpeed(SPEEDS[i]);
    }
  });

  // ------------------------------------------------------------------ drawing
  function place() {
    const box = letterbox(canvas.parentElement.clientWidth, canvas.parentElement.clientHeight);
    canvas.style.width = Math.round(box.width) + "px";
    canvas.style.height = Math.round(box.height) + "px";
    st.dirty = true;
  }

  function tick(now) {
    st.raf = 0;
    if (!st.active) { st.last = 0; return; }
    const dt = st.last ? Math.min(0.1, (now - st.last) / 1000) : 0;
    if (st.drew && dt > 0) st.quality.sample(dt * 1000);
    st.last = now;
    st.drew = false;
    const frame = st.frame;
    if (frame) {
      const d = frame.drone, reduced = prefersReducedMotion(win);
      const ego = { pose: [d.position[0], d.position[1], d.attitude[2]], speed: Math.hypot(d.velocity[0], d.velocity[1]), yaw_rate: 0 };
      st.follow = followStep(reduced ? makeFollow() : st.follow, ego, dt);
      if (st.mode === "free") {
        st.free ??= { dist: DRONE_FREE_DIST, yaw: d.attitude[2], pitch: 0.5 };
        st.free = { ...st.free, tx: d.position[0], ty: d.position[1], tz: d.position[2] };
      }
      if (frame.running && !reduced) st.spin += dt; // the blades turn while it flies
      const resized = fitFixed(canvas, st.quality.res);
      const moving = Math.hypot(st.follow.vx, st.follow.vy) + Math.abs(st.follow.vyaw) > 1e-3 || frame.running;
      if (resized || st.dirty || moving) {
        const vp = { x: 0, y: 0, width: canvas.width, height: canvas.height };
        const cam = droneCamera(st.mode, d, st.follow, st.free, vp.width, vp.height, frame.boxes);
        drawDroneView(ctx, vp, cam, frame, DRONE_LOOK, st.quality.effects, st.spin, st.trails.list, reduced);
        st.dirty = false;
        st.drew = true;
      }
    }
    st.raf = win.requestAnimationFrame(tick);
  }

  win.addEventListener("resize", () => { if (st.active) place(); });
  // A closed or reloaded page frees its drone session at once rather than after the idle timeout.
  win.addEventListener("pagehide", () => {
    if (st.id) win.fetch(`/api/sessions/${st.id}`, { method: "DELETE", keepalive: true });
  });
  win.addEventListener("synthax:quality", (e) => { st.quality = makeQuality(e.detail); st.dirty = true; });

  return {
    enter() {
      st.active = true;
      place();
      loadModels();
      pollTraining();
      if (st.id) openStream(); else newSession();
      if (st.id && st.watch) control({ cmd: "play" }); // watching resumes by itself
      if (!st.raf) st.raf = win.requestAnimationFrame(tick);
    },
    leave() {
      st.active = false;
      win.clearTimeout(st.trainTimer);
      control({ cmd: "pause" });
      closeStream();
    },
  };
}
