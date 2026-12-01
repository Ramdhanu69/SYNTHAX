// The "bring your own model" panels of the live page. DOM glue only; the logic is in the
// pure modules it imports. It talks to the JSON API and, for the live session, to app.js
// through the #driver select and the page's synthax:* window events.

import { badge, modelLabel, driverName, uploadProblem, uploadUrl, drivable } from "./models.js";
import {
  SERIES, TILE, chartHeight, drawBars, drawTile, formatComparison, jobRequest, progress, resultRows,
} from "./evalpanel.js";

const POLL_MS = 400;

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

  refreshModels();
  fillEvalScenes().catch((e) => { evalInfo.textContent = e.message; });
  return st;
}
