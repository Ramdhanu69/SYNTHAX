// The training screens' DOM: the "Train a bot" dialog (opened by a "synthax:train-open" event
// with { document } from the map editor or { junction: true }), the training panel (#/train)
// and the Learning journey (#/journey). The logic is training.js and journey.js. The journey
// plays in the Car screen's compare view through "synthax:compare" events, and moves on when
// the view sends "synthax:compare-done".

import {
  DURATIONS, CURVE, curveGeometry, drawCurve, formatDuration, formatSpeed, formatSteps, pctText, runState, stageLine,
  trainRequest,
} from "./training.js";
import {
  PAUSE_MS, compareDetail, journeyReduce, makeJourney, milestoneCaption, milestoneTitle, reportNames, reportRequest,
} from "./journey.js";
import { resultRows } from "./evalpanel.js";

const POLL_MS = 1000;
const EVAL_POLL_MS = 1000;
const STOPPING = "It stops at its next check and saves what it has learned.";
export const REPORT_BUSY = "The report card can run when nothing else is running: wait for the training or evaluation to finish, or stop it.";

async function call(win, method, path, body) {
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const resp = await win.fetch(path, init);
  const data = await resp.json().catch(() => ({}));
  if (resp.status === 403 && path.startsWith("/api/train")) throw new Error("Training is off in this window (the app was started with --no-train).");
  if (!resp.ok) throw new Error(data.error || `${resp.status} ${resp.statusText}`);
  return data;
}

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

export function startTraining(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const st = { target: null, duration: DURATIONS[0].id, timer: 0, shown: false, progress: null, status: null, info: null, journey: null };

  // ----------------------------------------------------------- the dialog
  const dialog = $("train-dialog");
  const say = (text) => setText($("train-dialog-info"), text);
  for (const d of DURATIONS) {
    const b = doc.createElement("button"), title = doc.createElement("strong"), text = doc.createElement("span");
    b.type = "button";
    b.className = "card";
    b.dataset.id = d.id;
    title.textContent = d.title;
    text.textContent = d.text;
    b.append(title, text);
    b.addEventListener("click", () => { st.duration = d.id; pressDuration(); });
    $("train-durations").appendChild(b);
  }
  function pressDuration() {
    for (const b of $("train-durations").children) b.setAttribute("aria-pressed", String(b.dataset.id === st.duration));
  }
  win.addEventListener("synthax:train-open", (ev) => {
    st.target = ev.detail;
    setText($("train-dialog-what"), st.target.document
      ? `The bot learns to drive "${st.target.document.name || "my map"}" by trial and error, starting from nothing.`
      : "The bot learns to cross the junction among traffic by trial and error, starting from nothing.");
    say("");
    pressDuration();
    $("train-dialog-start").disabled = false;
    dialog.showModal();
  });
  $("train-dialog-cancel").addEventListener("click", () => dialog.close());
  $("train-dialog-start").addEventListener("click", async () => {
    $("train-dialog-start").disabled = true;
    try {
      let target = st.target;
      if (target.document) {
        say("Saving the map");
        target = { map: (await call(win, "POST", "/api/custom/saved", target.document)).file };
      }
      say("Starting");
      await call(win, "POST", "/api/train/start", trainRequest(target, st.duration));
      dialog.close();
      win.location.hash = "#/train";
    } catch (e) {
      say(e.message);
      $("train-dialog-start").disabled = false;
    }
  });

  // ----------------------------------------------------- the training panel
  const info = (text) => setText($("train-info"), text);

  function drawCurveNow() {
    const canvas = $("train-curve"), dpr = win.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawCurve(ctx, curveGeometry(st.progress, w / dpr, h / dpr), w / dpr, h / dpr, CURVE);
  }

  function render() {
    const p = st.progress, s = st.status;
    setText($("train-what"), runState(s) || (p && p.run ? `Run ${p.run}` : ""));
    setText($("train-stage"), stageLine(p));
    const has = Boolean(p && p.run);
    setText($("train-steps"), has ? `${formatSteps(p.step)} of ${formatSteps(p.total_steps)}` : "-");
    setText($("train-speed"), has && s && s.running ? formatSpeed(p.steps_per_second) : "-");
    setText($("train-elapsed"), has ? formatDuration(p.wall_seconds) : "-");
    setText($("train-eta"), has && s && s.running ? formatDuration(p.eta_seconds) : "-");
    $("train-stop").disabled = !(s && s.running && !s.stopping);
    if (s && !s.running && $("train-info").textContent === STOPPING) info(""); // it has stopped
    $("train-watch").disabled = !has;
    drawCurveNow();
  }

  async function poll() {
    st.timer = 0;
    try {
      [st.status, st.progress] = await Promise.all([call(win, "GET", "/api/train/status"), call(win, "GET", "/api/train/progress")]);
    } catch (e) {
      info(e.message);
    }
    render();
    if (st.shown) st.timer = win.setTimeout(poll, POLL_MS);
  }

  $("train-stop").addEventListener("click", async () => {
    try {
      st.status = await call(win, "POST", "/api/train/stop");
      info(STOPPING);
      render();
    } catch (e) {
      info(e.message);
    }
  });

  // Drive the newest model of the run in the live view.
  $("train-watch").addEventListener("click", async () => {
    try {
      const m = await call(win, "GET", "/api/train/milestones");
      const model = m.latest || (m.milestones.length ? m.milestones[m.milestones.length - 1].model : null);
      if (!model) { info("Nothing to watch yet: the first model is saved a moment after training starts."); return; }
      const req = { scene: m.scene, seed: m.seed, driver: "model:" + model };
      if (m.params) req.params = m.params;
      const view = await call(win, "POST", "/api/sessions", req);
      win.dispatchEvent(new CustomEvent("synthax:adopt", { detail: { scene_id: m.scene, ...view } }));
      win.location.hash = "#/car";
    } catch (e) {
      info(e.message);
    }
  });

  // ---------------------------------------------------- the learning journey
  const jsay = (text) => setText($("journey-info"), text);

  async function showJourney() {
    try {
      st.info = await call(win, "GET", "/api/train/milestones");
    } catch (e) {
      jsay(e.message);
      return;
    }
    const list = $("journey-list"), ms = st.info.milestones;
    list.textContent = "";
    for (const m of ms) {
      const li = doc.createElement("li"), title = doc.createElement("strong"), text = doc.createElement("span");
      title.textContent = `${milestoneTitle(m)} · ${formatSteps(m.step)} steps · ${pctText(m.stage_success)}`;
      text.textContent = milestoneCaption(m);
      li.append(title, text);
      list.appendChild(li);
    }
    setText($("journey-what"), st.info.run ? `${st.info.map_name}: ${ms.length} saved moments of run ${st.info.run}.` : "No training run yet.");
    $("journey-play").disabled = ms.length < 2;
    $("journey-report").disabled = !ms.length;
    if (st.info.run && ms.length < 2) jsay("The journey needs at least two saved moments: the start and the end, or a stage passed.");
  }

  function journeyEvent(ev) {
    const out = journeyReduce(st.journey, ev);
    st.journey = out.state;
    if (out.show) win.dispatchEvent(new CustomEvent("synthax:compare", { detail: compareDetail(st.info, st.journey) }));
  }

  $("journey-play").addEventListener("click", () => {
    st.journey = makeJourney(st.info.milestones);
    journeyEvent({ type: "start" });
    win.location.hash = "#/car";
  });
  win.addEventListener("synthax:compare-done", () => {
    if (!st.journey || st.journey.phase !== "playing") return;
    journeyEvent({ type: "done" });
    if (st.journey.phase !== "between") return;
    win.setTimeout(() => {
      if ($("compare").hidden) journeyEvent({ type: "stop" }); // closed meanwhile
      else journeyEvent({ type: "next" });
    }, PAUSE_MS);
  });

  $("journey-report").addEventListener("click", async () => {
    const results = $("journey-results"), names = reportNames(st.info);
    $("journey-report").disabled = true;
    try {
      let view = await call(win, "POST", "/api/eval", reportRequest(st.info));
      while (view.status === "running") {
        jsay(`Grading: ${view.progress.done} of ${view.progress.total} tries`);
        await new Promise((r) => win.setTimeout(r, EVAL_POLL_MS));
        view = await call(win, "GET", "/api/eval/" + view.id);
      }
      results.textContent = "";
      for (const row of resultRows(view)) {
        const li = doc.createElement("li");
        li.textContent = `${names[row.model] || row.model}: ${row.text}`;
        results.appendChild(li);
      }
      jsay(view.status === "done" ? `The same ${view.spec.episodes} tries for each driver; the brackets are 95% ranges.` : `The report stopped: ${view.error || view.status}`);
    } catch (e) {
      jsay(e.message.startsWith("busy:") ? REPORT_BUSY : e.message);
    }
    $("journey-report").disabled = false;
  });

  win.addEventListener("resize", () => { if (st.shown) drawCurveNow(); });
  return {
    train: {
      enter() { st.shown = true; info(""); poll(); },
      leave() { st.shown = false; if (st.timer) win.clearTimeout(st.timer); st.timer = 0; },
    },
    journey: { enter() { jsay(""); showJourney(); } },
  };
}
