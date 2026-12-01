// The "bring your own model" panels of the live page. DOM glue only; the logic is in the
// pure modules it imports. It talks to the JSON API and, for the live session, to app.js
// through the #driver select and the page's synthax:* window events.

import { badge, modelLabel, driverName, uploadProblem, uploadUrl, drivable } from "./models.js";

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
      win.dispatchEvent(new CustomEvent("synthax:models", { detail: st.models }));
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
  refreshModels();

  return st;
}
