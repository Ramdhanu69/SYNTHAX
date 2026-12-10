// The "bring your own model" panels of the live page. DOM glue only; the logic is in the
// pure modules it imports. It talks to the JSON API and, for the live session, to app.js
// through the #driver select and the page's synthax:* window events.

import { badge, compareOptions, modelLabel, driverName, uploadProblem, uploadUrl, drivable } from "./models.js";
import {
  SERIES, TILE, chartHeight, drawBars, drawTile, formatComparison, jobRequest, progress, resultRows,
} from "./evalpanel.js";
import { SIDES, clockText, keyEvent, makeSync, sessionRequest, syncReduce } from "./compare.js";
import { FAILURES, browsable, episodeLabel, episodeUrl, failedEpisodes, failureCounts } from "./episodes.js";
import { THEME } from "./theme.js";
import { drawDemo, egoOf } from "./compose.js";
import { makeFollow, followStep } from "./camera.js";
import { TIERS, fitCanvas, pixelRatio } from "./renderer.js";
import { keyCommand, viewports } from "./viewmode.js";

const POLL_MS = 400;
const CONTROL_DT = 1 / 30; // s per control step (every environment's control rate)

async function api(win, method, path, body) {
  const init = { method, headers: {} };
  if (body instanceof ArrayBuffer) {
    init.headers["Content-Type"] = "application/octet-stream";
    init.body = body;
  } else if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const resp = await win.fetch(path, init);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.error || resp.status + " " + resp.statusText);
  return data;
}

function el(doc, tag, cls, text) {
  const e = doc.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function startDashboard(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const st = { models: [] };

  // ------------------------------------------------------------ models
  const info = $("model-info");

  // The #driver select of app.js offers every model that can drive the chosen scene.
  function fillDrivers() {
    const select = $("driver"), current = select.value;
    for (const opt of [...select.options]) if (opt.value.startsWith("model:")) opt.remove();
    for (const m of drivable(st.models)) {
      const opt = doc.createElement("option");
      opt.value = driverName(m.id);
      opt.textContent = "model: " + modelLabel(m);
      select.appendChild(opt);
    }
    if ([...select.options].some((o) => o.value === current)) select.value = current;
  }

  function drive(model) {
    const select = $("driver");
    select.value = driverName(model.id);
    select.dispatchEvent(new Event("change"));
    info.textContent = `${modelLabel(model)} drives the live session (Load scene if none is running)`;
  }

  function showModels() {
    const list = $("model-list");
    list.textContent = "";
    for (const m of st.models) {
      const b = badge(m), li = el(doc, "li");
      const name = el(doc, "span", "model-name", modelLabel(m));
      name.title = m.id;
      const tag = el(doc, "span", "badge " + b.kind, b.text);
      tag.title = b.title;
      const go = el(doc, "button", "", "Drive");
      go.type = "button";
      go.setAttribute("aria-label", `Drive with ${modelLabel(m)}`); // eight buttons that all say "Drive" tell nobody which is which
      go.disabled = !drivable([m]).length;
      go.addEventListener("click", () => drive(m));
      li.append(name, tag, go);
      list.appendChild(li);
    }
  }

  async function refreshModels() {
    try {
      const scene = $("scene-select").value || "junction";
      st.models = (await api(win, "GET", "/api/models?scene=" + encodeURIComponent(scene))).models;
      showModels();
      fillDrivers();
      if ($("eval-scene").value) await refreshEvalModels();
    } catch (e) {
      info.textContent = e.message;
    }
  }

  $("model-file").addEventListener("change", async (ev) => {
    const file = ev.target.files[0];
    ev.target.value = "";
    if (!file) return;
    const problem = uploadProblem(file.name, file.size);
    if (problem) { info.textContent = problem; return; }
    try {
      info.textContent = "uploading " + file.name;
      const out = await api(win, "POST", uploadUrl(file.name), await file.arrayBuffer());
      info.textContent = `uploaded ${out.model.name} as ${out.id}`;
      await refreshModels();
    } catch (e) {
      info.textContent = e.message;
    }
  });
  $("scene-select").addEventListener("change", refreshModels);
  win.addEventListener("synthax:scene", refreshModels);

  // -------------------------------------------------------- evaluation
  const evalInfo = $("eval-info");
  const tiles = SERIES.map((s) => {
    const c = doc.createElement("canvas");
    c.width = c.height = TILE;
    drawTile(c.getContext("2d"), s);
    return c;
  });

  // Models to evaluate: those that fit the evaluation's scene, the checked ones kept.
  async function refreshEvalModels() {
    const scene = $("eval-scene").value;
    const models = (await api(win, "GET", "/api/models?scene=" + encodeURIComponent(scene))).models;
    const box = $("eval-models");
    const checked = new Set([...box.querySelectorAll("input:checked")].map((i) => i.value));
    if (!box.childElementCount) checked.add("oracle");
    box.textContent = "";
    for (const m of drivable(models)) {
      const label = el(doc, "label", "check"), input = el(doc, "input");
      input.type = "checkbox";
      input.name = "eval-model";
      input.value = m.id;
      input.checked = checked.has(m.id);
      label.append(input, el(doc, "span", "", modelLabel(m)));
      box.appendChild(label);
    }
  }

  async function fillEvalScenes() {
    const select = $("eval-scene");
    const scenes = (await api(win, "GET", "/api/scenes")).scenes.filter((s) => !s.error && s.id !== "level");
    select.textContent = "";
    for (const s of scenes) {
      const opt = el(doc, "option", "", s.kind === "generator" ? s.id + " (generated per seed)" : s.name || s.id);
      opt.value = s.id;
      select.appendChild(opt);
    }
    select.value = "junction";
    $("eval-traffic").disabled = select.value !== "junction";
    await refreshEvalModels();
  }

  function showJob(view) {
    st.job = view;
    $("eval-progress").value = progress(view);
    $("eval-cancel").disabled = view.status !== "running";
    $("eval-start").disabled = view.status === "running";
    const rows = resultRows(view), chart = $("eval-chart");
    chart.width = chart.clientWidth || 276;
    chart.height = chartHeight(rows);
    const ctx = chart.getContext("2d");
    const ink = win.getComputedStyle(doc.documentElement).getPropertyValue("--ink").trim() || "#1d2330";
    drawBars(ctx, rows, chart.width, tiles.map((t) => ctx.createPattern(t, "repeat")), ink);
    const list = $("eval-results");
    list.textContent = "";
    for (const row of rows) {
      const li = el(doc, "li"), swatch = el(doc, "canvas", "swatch");
      swatch.width = swatch.height = 14;
      const sctx = swatch.getContext("2d");
      sctx.fillStyle = sctx.createPattern(tiles[row.i % tiles.length], "repeat");
      sctx.fillRect(0, 0, 14, 14);
      li.append(swatch, el(doc, "strong", "", row.model + ": "), el(doc, "span", "", row.text));
      list.appendChild(li);
    }
    for (const c of view.comparisons) list.appendChild(el(doc, "li", "comparison", formatComparison(c)));
    const { done, total } = view.progress;
    evalInfo.textContent = view.status === "running" ? `${done} of ${total} episodes` : `${view.status}: ${done} of ${total} episodes` + (view.error ? ` (${view.error})` : "");
    win.dispatchEvent(new CustomEvent("synthax:job", { detail: view }));
  }

  async function poll(id) {
    try {
      const view = await api(win, "GET", "/api/eval/" + id);
      showJob(view);
      if (view.status === "running") win.setTimeout(() => poll(id), POLL_MS);
    } catch (e) {
      evalInfo.textContent = e.message;
      $("eval-start").disabled = false;
    }
  }

  $("eval-scene").addEventListener("change", () => {
    $("eval-traffic").disabled = $("eval-scene").value !== "junction";
    refreshEvalModels().catch((e) => { evalInfo.textContent = e.message; });
  });
  $("eval-start").addEventListener("click", async () => {
    try {
      const body = jobRequest({
        models: [...$("eval-models").querySelectorAll("input:checked")].map((i) => i.value),
        scene: $("eval-scene").value, trafficLevel: $("eval-traffic").value, world: $("eval-world").value,
        episodes: Number($("eval-episodes").value), seedStart: Number($("eval-seed").value),
      });
      const view = await api(win, "POST", "/api/eval", body);
      showJob(view);
      win.setTimeout(() => poll(view.id), POLL_MS);
    } catch (e) {
      evalInfo.textContent = e.message;
    }
  });
  $("eval-cancel").addEventListener("click", async () => {
    if (!st.job) return;
    try {
      showJob(await api(win, "POST", `/api/eval/${st.job.id}/cancel`));
    } catch (e) {
      evalInfo.textContent = e.message;
    }
  });

  // ------------------------------------------------------- A/B compare
  // Two sessions of the scenario form's scene and seed; compare.js keeps them in step.
  const cmp = { sync: makeSync(CONTROL_DT), sids: {}, scenes: {}, frames: {}, follow: {}, models: {}, labels: {}, raf: 0, last: 0 };
  const box = $("compare");

  // Tells the learning journey (trainview.js) with "synthax:compare-done" when both episodes end.
  function apply(ev) {
    if (!ev) return;
    const before = cmp.sync.phase;
    const out = syncReduce(cmp.sync, ev);
    cmp.sync = out.state;
    for (const c of out.commands) send(c);
    if (before !== "done" && cmp.sync.phase === "done") win.dispatchEvent(new Event("synthax:compare-done"));
  }

  async function send({ side, body }) {
    const sid = cmp.sids[side];
    try {
      const { frame } = await api(win, "POST", `/api/sessions/${sid}/control`, body);
      if (cmp.sids[side] !== sid) return;
      cmp.frames[side] = frame;
      apply({ type: "frame", side, frame });
    } catch (e) {
      setText($("compare-status-" + side), e.message);
      apply({ type: "error", side });
    }
  }

  async function dropSessions() {
    const old = Object.values(cmp.sids).filter(Boolean);
    cmp.sids = {};
    await Promise.all(old.map((sid) => api(win, "DELETE", "/api/sessions/" + sid).catch(() => {})));
  }

  // The two sides from the selects and the Scenario panel, or from a "synthax:compare" request.
  function formRequest() {
    return {
      models: { a: $("compare-a").value, b: $("compare-b").value },
      seed: Number($("seed").value), traffic: Number($("traffic-level").value), scene: $("scene-select").value,
    };
  }

  async function loadCompare(req = formRequest()) {
    const { models, seed, traffic: level, scene } = req;
    await dropSessions();
    apply({ type: "load" });
    cmp.models = models;
    await Promise.all(SIDES.map(async (s) => {
      try {
        const view = await api(win, "POST", "/api/sessions", sessionRequest(scene, seed, level, models[s]));
        cmp.sids[s] = view.id;
        cmp.scenes[s] = view.scene;
        cmp.frames[s] = view.frame;
        cmp.follow[s] = makeFollow();
        setText($("compare-status-" + s), "");
        apply({ type: "loaded", side: s, frame: view.frame, dt: CONTROL_DT });
      } catch (e) {
        setText($("compare-status-" + s), e.message);
      }
    }));
  }

  function setText(node, text) {
    if (node.textContent !== text) node.textContent = text;
  }

  function drawSide(s, dt) {
    const canvas = $("compare-view-" + s), scene = cmp.scenes[s], frame = cmp.frames[s];
    if (!scene || !frame || !egoOf(frame)) return;
    const ratio = pixelRatio(win, TIERS.high);
    fitCanvas(canvas, ratio);
    cmp.follow[s] = followStep(cmp.follow[s], { pose: egoOf(frame).pose, speed: frame.ego.speed, yaw_rate: frame.ego.yaw_rate }, dt);
    drawDemo(canvas.getContext("2d"), scene, frame, cmp.follow[s], viewports("chase", canvas.width, canvas.height), THEME, TIERS.high, ratio);
    const v = cmp.sync[s];
    setText($("compare-status-" + s), `${cmp.labels[s] || cmp.models[s]} · step ${frame.step}${v.outcome ? " · " + v.outcome : ""}`);
  }

  function frameLoop(ms) {
    cmp.raf = 0;
    if (box.hidden) return;
    const now = ms / 1000, dt = cmp.last ? Math.min(0.1, now - cmp.last) : 0;
    cmp.last = now;
    apply({ type: "tick", now });
    for (const s of SIDES) drawSide(s, dt);
    setText($("compare-clock"), clockText(cmp.sync, now));
    $("compare-play").textContent = cmp.sync.phase === "running" ? "Pause" : "Play";
    cmp.raf = win.requestAnimationFrame(frameLoop);
  }

  // `picks` and `labels` (a journey pair's models and names) are shown in the selects when given.
  function fillCompareModels(picks = {}, labels = {}) {
    const choices = compareOptions(st.models, picks, labels);
    for (const s of SIDES) {
      const select = $("compare-" + s), current = select.value;
      select.textContent = "";
      for (const o of choices[s].options) {
        const opt = el(doc, "option", "", o.text);
        opt.value = o.value;
        select.appendChild(opt);
      }
      if (choices[s].selected !== null) select.value = choices[s].selected;
      else if ([...select.options].some((o) => o.value === current)) select.value = current;
      else if (s === "b" && select.options.length > 1) select.selectedIndex = 1;
    }
  }

  const nowS = () => win.performance.now() / 1000;
  function openCompare() {
    box.hidden = false;
    cmp.last = 0;
    if (!cmp.raf) cmp.raf = win.requestAnimationFrame(frameLoop);
  }
  function caption(text) {
    $("compare-caption").hidden = !text;
    setText($("compare-caption"), text || "");
  }
  $("compare-open").addEventListener("click", () => {
    fillCompareModels();
    openCompare();
  });
  // Another screen asks for two models on a scene and seed, with labels and a caption, playing at once.
  win.addEventListener("synthax:compare", async (ev) => {
    const d = ev.detail;
    openCompare();
    caption(d.caption);
    cmp.labels = d.labels || {};
    fillCompareModels(d.models, cmp.labels);
    await loadCompare({ models: d.models, seed: d.seed, traffic: d.traffic, scene: d.scene });
    apply({ type: "play", now: nowS() });
  });
  $("compare-close").addEventListener("click", async () => {
    box.hidden = true;
    caption("");
    apply({ type: "close" });
    await dropSessions();
  });
  $("compare-load").addEventListener("click", () => {
    cmp.labels = {};
    caption("");
    loadCompare();
  });
  $("compare-play").addEventListener("click", () => apply({ type: "toggle", now: nowS() }));
  $("compare-step").addEventListener("click", () => apply({ type: "step", now: nowS() }));
  $("compare-reset").addEventListener("click", () => apply({ type: "reset", now: nowS() }));
  // While the compare view is open its keys (the demo view's) go to it alone.
  win.addEventListener("keydown", (ev) => {
    if (box.hidden) return;
    const t = ev.target, editable = t && (t.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(t.tagName));
    const cmd = keyCommand(ev, editable);
    if (!cmd) return;
    ev.preventDefault();
    ev.stopPropagation();
    apply(keyEvent(cmp.sync, cmd, nowS()));
  }, true);
  win.addEventListener("pagehide", () => {
    for (const sid of Object.values(cmp.sids)) if (sid) win.fetch("/api/sessions/" + sid, { method: "DELETE", keepalive: true });
  });

  // --------------------------------------------------- episode browser
  // Failed episodes of the last finished job; a replay re-runs one on the server and shows
  // its trace in the demo view, on its own scene until "Live" brings the session back.
  const browser = { view: null, replaying: false };

  function fillOptions(select, values, labels) {
    const current = select.value;
    select.textContent = "";
    values.forEach((v, i) => {
      const opt = el(doc, "option", "", labels[i]);
      opt.value = v;
      select.appendChild(opt);
    });
    select.value = values.includes(current) ? current : "all";
  }

  function showEpisodes() {
    const view = browser.view, list = $("episode-list");
    list.textContent = "";
    if (!view) return;
    const counts = failureCounts(view), models = view.spec.models;
    const total = (m) => FAILURES.reduce((n, k) => n + counts[m][k], 0);
    fillOptions($("episode-model"), ["all", ...models], ["all models", ...models.map((m) => `${m} (${total(m)})`)]);
    fillOptions($("episode-outcome"), ["all", ...FAILURES], ["all failures", ...FAILURES]);
    const eps = failedEpisodes(view, { model: $("episode-model").value, outcome: $("episode-outcome").value });
    setText($("episode-info"), eps.length ? `${eps.length} failed episodes` : "no failed episodes");
    for (const ep of eps) {
      const li = el(doc, "li"), go = el(doc, "button", "", "Replay");
      go.type = "button";
      go.addEventListener("click", () => replayEpisode(ep));
      li.append(el(doc, "span", "", episodeLabel(ep)), go);
      list.appendChild(li);
    }
  }

  async function replayEpisode(ep) {
    try {
      setText($("episode-info"), `re-running ${ep.model} on seed ${ep.seed}`);
      const out = await api(win, "GET", episodeUrl(browser.view.id, ep.model, ep.seed));
      const kind = $("view-kind");
      if (kind.value !== "demo") { kind.value = "demo"; kind.dispatchEvent(new Event("change")); }
      browser.replaying = true;
      win.dispatchEvent(new CustomEvent("synthax:scene", { detail: out.scene }));
      win.dispatchEvent(new CustomEvent("synthax:trace", { detail: out.trace }));
      setText($("episode-info"), `replaying ${episodeLabel(ep)}; press Live to go back`);
    } catch (e) {
      setText($("episode-info"), e.message);
    }
  }

  win.addEventListener("synthax:job", (ev) => {
    const finished = browsable(ev.detail);
    $("episodes-panel").hidden = !finished;
    if (finished && (!browser.view || browser.view.id !== ev.detail.id || browser.view.status !== ev.detail.status)) {
      browser.view = ev.detail;
      showEpisodes();
    }
  });
  $("episode-model").addEventListener("change", showEpisodes);
  $("episode-outcome").addEventListener("change", showEpisodes);
  $("scrub-exit").addEventListener("click", () => {
    if (!browser.replaying) return;
    browser.replaying = false;
    win.dispatchEvent(new Event("synthax:ready")); // app.js sends the live scene and frame again
  });

  refreshModels();
  fillEvalScenes().catch((e) => { evalInfo.textContent = e.message; });
  return st;
}
