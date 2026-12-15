// The Custom screen: a top-down map editor on a canvas. Pan with a drag on empty ground
// (or the right button) and zoom with the wheel; draw boxes and walls by dragging, click
// for cones, the start, the goal and route waypoints, drag anything to move it. "Test it"
// loads the map into a session (POST /api/custom/load) and hands it to the Car screen
// (app.js) with a "synthax:adopt" event. The car is driven by the path follower, a loaded
// model that fits custom maps, or the random driver. Maps are saved and opened through
// /api/custom/saved. The view maths and drawing are pure; startEditor does the DOM.

import {
  FULL, GRID, KINDS, addObstacle, addWaypoint, deleteSelection, hitTest, load, makeEditor, moveSelection, newMap, redo,
  resizeSelection, rotateSelection, select, setGoal, setName, setSize, setStart, sizeNote, toDocument, undo,
} from "./editor.js";
import { mapContext, mapWarning, trainedModels } from "./carconsole.js";
import { PREVIEW } from "./home.js";
import { PRESETS } from "./presets.js";

export const TOOLS = [
  { id: "select", label: "Select", tip: "Click something to select it and drag it to move it. Drag empty ground to move the map." },
  { id: "box", label: "Box", tip: "Drag to draw a box." },
  { id: "wall", label: "Wall", tip: "Drag along the line of a wall." },
  { id: "cone", label: "Cone", tip: "Click to place a cone." },
  { id: "start", label: "Start", tip: "Click where the car starts. Turn it with the rotate buttons." },
  { id: "goal", label: "Goal", tip: "Click where the car should go." },
  { id: "route", label: "Route (optional, for the expert driver)", tip: "Click to add the next waypoint; the path follower drives start, waypoints, goal. Drag a waypoint to move it." },
];

// The route is only for the path follower (a trained bot is never told it), so the map shows it
// only while the Route tool is in use, a waypoint is selected or a server error points at one.
export function routeShown(tool, selection, errors = []) {
  return tool === "route" || selection?.type === "waypoint" || errorTargets(errors).some((t) => t.type === "waypoint");
}
export const COLORS = { ...PREVIEW.custom, wall: "#5d7d73", cone: "#ff9f43", select: "#ffe08a", error: "#ff5a5a", text: "#cdeee2", bot: "#c7a6ff" };
const MARGIN = 0.6; // m around the map when fitted
const MIN_SCALE = 8, MAX_SCALE = 400; // px per metre
const WALL_THICKNESS = KINDS.wall.h;
const CAR = [0.5, 0.24]; // m, the car's length and width

// A view that shows the whole map in a w x h pixel canvas. World y points up.
export function fitView(size, w, h) {
  const sw = size[0] + 2 * MARGIN, sh = size[1] + 2 * MARGIN;
  const scale = Math.min(w / sw, h / sh);
  return { scale, ox: (w - size[0] * scale) / 2, oy: (h + size[1] * scale) / 2 };
}

export function toScreen(v, x, y) {
  return [v.ox + x * v.scale, v.oy - y * v.scale];
}

export function toWorld(v, sx, sy) {
  return [(sx - v.ox) / v.scale, (v.oy - sy) / v.scale];
}

// Zoom by `factor` keeping the world point under (sx, sy) where it is.
export function zoomAt(v, sx, sy, factor) {
  const scale = Math.min(MAX_SCALE, Math.max(MIN_SCALE, v.scale * factor));
  const [x, y] = toWorld(v, sx, sy);
  return { scale, ox: sx - x * scale, oy: sy + y * scale };
}

export function panBy(v, dx, dy) {
  return { ...v, ox: v.ox + dx, oy: v.oy + dy };
}

// The obstacle a drag from a to b draws: a box spans the rectangle; a wall runs along the
// drag's longer side with the wall thickness. A drag shorter than a grid step gives the
// kind's default size at a.
export function dragShape(kind, a, b) {
  const dx = Math.abs(b[0] - a[0]), dy = Math.abs(b[1] - a[1]);
  if (Math.max(dx, dy) < GRID) return { x: a[0], y: a[1], size: KINDS[kind] };
  const x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2;
  if (kind === "wall") return { x, y, size: dx >= dy ? { w: dx, h: WALL_THICKNESS } : { w: WALL_THICKNESS, h: dy } };
  return { x, y, size: { w: Math.max(dx, GRID), h: Math.max(dy, GRID) } };
}

// The driver choices for the custom car: the path follower, loaded models that fit custom
// maps (entries from GET /api/models for a custom scene), then the random driver.
export function driverOptions(models, here = null) {
  const loaded = trainedModels(models || [], here).map((m) => ({ value: m.driver, label: "Model: " + m.label, ...("match" in m ? { match: m.match } : {}) }));
  return [{ value: "path", label: "Path follower" }, ...loaded, { value: "random", label: "Random driver" }];
}

// Where a server error is, in plain words: "obstacles[2].w" is "Object 3", "route[0]" "Route point 1".
export function plainWhere(where) {
  const n = (m) => Number(m) + 1;
  let m;
  if ((m = /^obstacles\[(\d+)\]/.exec(where))) return `Object ${n(m[1])}`;
  if ((m = /^route\[(\d+)\]/.exec(where))) return `Route point ${n(m[1])}`;
  if ((m = /^bots\[(\d+)\]/.exec(where))) return `Bot ${n(m[1])}`;
  const words = { start: "The start", goal: "The goal", route: "The route", obstacles: "The objects", bots: "The bots",
    name: "The name", scene: "The map", document: "The map" };
  return words[where] || (/^size/.test(where) ? "The map size" : where);
}

// The selections that server errors point at ("obstacles[2].w", "route[0]", "start", ...).
export function errorTargets(errors) {
  const out = [];
  for (const e of errors || []) {
    const m = /^(obstacles|route)\[(\d+)\]/.exec(e.where) || /^(start|goal)\b/.exec(e.where);
    if (!m) continue;
    const type = { obstacles: "obstacle", route: "waypoint", start: "start", goal: "goal" }[m[1]];
    out.push({ type, index: m[2] === undefined ? 0 : Number(m[2]) });
  }
  return out;
}

const deg = (a) => Math.round((a * 180) / Math.PI);
const KIND_NAMES = { box: "Box", wall: "Wall", cone: "Cone" };

// The selection in plain words.
export function selectionText(ed) {
  const sel = ed.selection, d = ed.doc;
  if (!sel) return "Nothing selected";
  if (sel.type === "obstacle") {
    const o = d.obstacles[sel.index];
    return `${KIND_NAMES[o.kind]} ${sel.index + 1}: ${o.w.toFixed(2)} x ${o.h.toFixed(2)} m, turned ${deg(o.yaw)}°`;
  }
  if (sel.type === "waypoint") {
    const p = d.route[sel.index];
    return `Waypoint ${sel.index + 1} at ${p[0].toFixed(2)}, ${p[1].toFixed(2)} m`;
  }
  if (sel.type === "start") return `Start at ${d.start[0].toFixed(2)}, ${d.start[1].toFixed(2)} m, facing ${deg(d.start[2])}°`;
  return `Goal at ${d.goal[0].toFixed(2)}, ${d.goal[1].toFixed(2)} m`;
}

function poly(ctx, v, points) {
  ctx.beginPath();
  points.forEach(([x, y], i) => {
    const [sx, sy] = toScreen(v, x, y);
    if (i) ctx.lineTo(sx, sy);
    else ctx.moveTo(sx, sy);
  });
}

function boxPath(ctx, v, x, y, w, h, yaw) {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  const corner = (a, b) => [x + c * a - s * b, y + s * a + c * b];
  poly(ctx, v, [corner(-w / 2, -h / 2), corner(w / 2, -h / 2), corner(w / 2, h / 2), corner(-w / 2, h / 2)]);
  ctx.closePath();
}

function dot(ctx, v, x, y, r) {
  const [sx, sy] = toScreen(v, x, y);
  ctx.beginPath();
  ctx.arc(sx, sy, r, 0, 2 * Math.PI);
}

const same = (a, b) => a && b && a.type === b.type && a.index === b.index;

// Draw the editor into a w x h canvas. `ghost` is an obstacle being drawn; `errors` are
// server errors, whose targets get a red outline; `showRoute` false leaves the route out.
export function drawEditor(ctx, ed, v, w, h, { ghost = null, errors = [], showRoute = true } = {}) {
  const d = ed.doc, c = COLORS, bad = errorTargets(errors);
  const marked = (sel) => (bad.some((b) => same(b, sel)) ? c.error : same(ed.selection, sel) ? c.select : null);
  ctx.fillStyle = "#0a1210";
  ctx.fillRect(0, 0, w, h);
  const [x0, y0] = toScreen(v, 0, d.size[1]);
  ctx.fillStyle = c.bg;
  ctx.fillRect(x0, y0, d.size[0] * v.scale, d.size[1] * v.scale);
  ctx.strokeStyle = c.grid;
  ctx.lineWidth = 1;
  const step = GRID * v.scale >= 8 ? GRID : 1; // grid lines no closer than 8 px
  for (let x = 0; x <= d.size[0] + 1e-9; x += step) { poly(ctx, v, [[x, 0], [x, d.size[1]]]); ctx.stroke(); }
  for (let y = 0; y <= d.size[1] + 1e-9; y += step) { poly(ctx, v, [[0, y], [d.size[0], y]]); ctx.stroke(); }
  ctx.strokeStyle = c.text;
  ctx.lineWidth = 2;
  boxPath(ctx, v, d.size[0] / 2, d.size[1] / 2, d.size[0], d.size[1], 0);
  ctx.stroke();

  d.obstacles.forEach((o, i) => {
    boxPath(ctx, v, o.x, o.y, o.w, o.h, o.yaw);
    ctx.fillStyle = o.kind === "cone" ? c.cone : o.kind === "wall" ? c.wall : c.block;
    ctx.fill();
    const mark = marked({ type: "obstacle", index: i });
    if (mark) { ctx.strokeStyle = mark; ctx.lineWidth = 3; ctx.stroke(); }
  });
  if (ghost) {
    boxPath(ctx, v, ghost.x, ghost.y, ghost.size.w, ghost.size.h, 0);
    ctx.strokeStyle = c.select;
    ctx.setLineDash([6, 4]);
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.setLineDash([]);
  }

  for (const bot of d.bots) {
    ctx.strokeStyle = c.bot;
    ctx.lineWidth = 2;
    ctx.setLineDash([4, 4]);
    poly(ctx, v, [bot.start, ...bot.route]);
    ctx.stroke();
    ctx.setLineDash([]);
    boxPath(ctx, v, bot.start[0], bot.start[1], CAR[0], CAR[1], bot.start[2]);
    ctx.fillStyle = c.bot;
    ctx.fill();
  }

  if (showRoute) {
    ctx.strokeStyle = c.route;
    ctx.lineWidth = 3;
    ctx.setLineDash([10, 6]);
    poly(ctx, v, [d.start, ...d.route, d.goal]);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = "12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    d.route.forEach((p, i) => {
      dot(ctx, v, p[0], p[1], 9);
      ctx.fillStyle = c.route;
      ctx.fill();
      const mark = marked({ type: "waypoint", index: i });
      if (mark) { ctx.strokeStyle = mark; ctx.lineWidth = 3; ctx.stroke(); }
      const [sx, sy] = toScreen(v, p[0], p[1]);
      ctx.fillStyle = c.bg;
      ctx.fillText(String(i + 1), sx, sy);
    });
  }

  dot(ctx, v, d.goal[0], d.goal[1], Math.max(6, 0.4 * v.scale));
  ctx.strokeStyle = marked({ type: "goal", index: 0 }) || c.goal;
  ctx.lineWidth = 3;
  ctx.stroke();
  boxPath(ctx, v, d.start[0], d.start[1], CAR[0], CAR[1], d.start[2]);
  ctx.fillStyle = c.car;
  ctx.fill();
  const startMark = marked({ type: "start", index: 0 });
  if (startMark) { ctx.strokeStyle = startMark; ctx.lineWidth = 3; ctx.stroke(); }
  const nose = [d.start[0] + 0.45 * Math.cos(d.start[2]), d.start[1] + 0.45 * Math.sin(d.start[2])];
  ctx.strokeStyle = c.start;
  ctx.lineWidth = 3;
  poly(ctx, v, [d.start, nose]);
  ctx.stroke();
}

// --------------------------------------------------------------------- DOM

async function postJson(win, path, body) {
  const resp = await win.fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return { ok: resp.ok, body: await resp.json().catch(() => ({})) };
}

async function getJson(win, path) {
  const resp = await win.fetch(path);
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(body.error || `${resp.status} ${resp.statusText}`);
  return body;
}

function fillSelect(doc, select, options) {
  const keep = select.value;
  select.textContent = "";
  for (const o of options) {
    const opt = doc.createElement("option");
    opt.value = o.value;
    opt.textContent = o.label;
    select.appendChild(opt);
  }
  if (options.some((o) => o.value === keep)) select.value = keep;
}

// Wire the Custom screen; returns { enter, leave } for the router.
export function startEditor(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const canvas = $("editor-canvas"), ctx = canvas.getContext("2d");
  const st = { ed: makeEditor(newMap()), view: null, tool: "select", drag: null, ghost: null, errors: [], drags: 0, shown: false, sceneId: null, limited: false };

  const info = (text, isError = false) => {
    $("editor-info").textContent = text;
    $("editor-info").classList.toggle("error", isError);
  };
  // A limit note stays until the next edit, so it never outlives the full map it describes.
  const limit = (text) => {
    st.limited = true;
    info(text, true);
  };

  function showErrors(errors) {
    st.errors = errors;
    const list = $("editor-errors");
    list.textContent = "";
    for (const e of errors) {
      const li = doc.createElement("li");
      li.textContent = `${plainWhere(e.where)}: ${e.message}`;
      list.appendChild(li);
    }
  }

  function draw() {
    const dpr = win.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h || !st.view) {
      canvas.width = w;
      canvas.height = h;
      st.view = fitView(st.ed.doc.size, w, h);
    }
    drawEditor(ctx, st.ed, st.view, w, h, { ghost: st.ghost, errors: st.errors, showRoute: showingRoute() });
  }

  const showingRoute = () => routeShown(st.tool, st.ed.selection, st.errors);

  // After every change: the panel shows the document, old server errors go, and the map redraws.
  function changed(edited = true) {
    const d = st.ed.doc, sel = st.ed.selection;
    if (edited) showErrors([]);
    if (edited && st.limited) {
      st.limited = false;
      info("");
    }
    if (doc.activeElement !== $("editor-name")) $("editor-name").value = d.name;
    $("editor-width").value = String(d.size[0]);
    $("editor-height").value = String(d.size[1]);
    $("editor-selection").textContent = selectionText(st.ed);
    const obstacle = sel && sel.type === "obstacle" ? d.obstacles[sel.index] : null;
    $("editor-size-row").hidden = !obstacle;
    if (obstacle) {
      $("editor-w").value = String(obstacle.w);
      $("editor-h").value = String(obstacle.h);
    }
    $("editor-rotate-left").disabled = $("editor-rotate-right").disabled = !sel || !["obstacle", "start"].includes(sel.type);
    $("editor-delete").disabled = !sel || !["obstacle", "waypoint"].includes(sel.type);
    $("editor-undo").disabled = !st.ed.undo.length;
    $("editor-redo").disabled = !st.ed.redo.length;
    draw();
  }

  function useTool(id) {
    st.tool = id;
    for (const b of $("editor-tools").children) b.setAttribute("aria-pressed", String(b.dataset.tool === id));
    canvas.style.cursor = id === "select" ? "default" : "crosshair";
    if (st.view) draw(); // the route shows only with the Route tool
  }

  for (const t of TOOLS) {
    const b = doc.createElement("button");
    b.type = "button";
    b.dataset.tool = t.id;
    b.textContent = t.label;
    b.title = t.tip;
    b.addEventListener("click", () => useTool(t.id));
    $("editor-tools").appendChild(b);
  }

  const world = (ev) => {
    const r = canvas.getBoundingClientRect(), dpr = canvas.width / Math.max(1, r.width);
    return toWorld(st.view, (ev.clientX - r.left) * dpr, (ev.clientY - r.top) * dpr);
  };
  const pixels = (ev) => {
    const r = canvas.getBoundingClientRect(), dpr = canvas.width / Math.max(1, r.width);
    return [(ev.clientX - r.left) * dpr, (ev.clientY - r.top) * dpr];
  };
  const moveDrag = () => ({ kind: "move", group: `drag-${++st.drags}` });

  canvas.addEventListener("pointerdown", (ev) => {
    canvas.setPointerCapture(ev.pointerId);
    const [x, y] = world(ev), ed = st.ed;
    if (ev.button !== 0) { st.drag = { kind: "pan", at: pixels(ev) }; return; }
    // A hidden route's waypoints cannot be picked; whatever is under them can.
    const hit = hitTest(showingRoute() ? ed : { ...ed, doc: { ...ed.doc, route: [] } }, x, y);
    if (st.tool === "select") {
      select(ed, hit);
      st.drag = hit ? moveDrag() : { kind: "pan", at: pixels(ev) };
      changed(false);
    } else if (st.tool === "box" || st.tool === "wall") {
      st.drag = { kind: "draw", from: [x, y] };
    } else if (st.tool === "cone") {
      const added = addObstacle(ed, "cone", x, y);
      changed();
      if (!added) limit(FULL.obstacles);
    } else if (st.tool === "route" && hit && hit.type === "waypoint") {
      select(ed, hit);
      st.drag = moveDrag();
      changed(false);
    } else {
      const added = ({ start: setStart, goal: setGoal, route: addWaypoint })[st.tool](ed, x, y);
      st.drag = added === false ? null : moveDrag(); // a refused waypoint must not drag whatever was selected before
      changed();
      if (added === false) limit(FULL.route);
    }
  });
  canvas.addEventListener("pointermove", (ev) => {
    const drag = st.drag;
    if (!drag) return;
    if (drag.kind === "pan") {
      const at = pixels(ev);
      st.view = panBy(st.view, at[0] - drag.at[0], at[1] - drag.at[1]);
      drag.at = at;
      draw();
    } else if (drag.kind === "move") {
      if (moveSelection(st.ed, ...world(ev), drag.group)) changed();
    } else {
      st.ghost = dragShape(st.tool, drag.from, world(ev));
      draw();
    }
  });
  const endDrag = (ev) => {
    const drag = st.drag;
    st.drag = null;
    if (drag && drag.kind === "draw") {
      const shape = dragShape(st.tool, drag.from, world(ev));
      st.ghost = null;
      const added = addObstacle(st.ed, st.tool, shape.x, shape.y, shape.size);
      changed();
      if (!added) limit(FULL.obstacles);
    }
  };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", () => { st.drag = null; st.ghost = null; draw(); });
  canvas.addEventListener("contextmenu", (ev) => ev.preventDefault());
  canvas.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    st.view = zoomAt(st.view, ...pixels(ev), Math.exp(-ev.deltaY * 0.0015));
    draw();
  }, { passive: false });

  const act = (fn) => () => { if (fn()) changed(); };
  $("editor-undo").addEventListener("click", act(() => undo(st.ed)));
  $("editor-redo").addEventListener("click", act(() => redo(st.ed)));
  $("editor-delete").addEventListener("click", act(() => deleteSelection(st.ed)));
  $("editor-rotate-left").addEventListener("click", act(() => rotateSelection(st.ed, 1)));
  $("editor-rotate-right").addEventListener("click", act(() => rotateSelection(st.ed, -1)));
  $("editor-fit").addEventListener("click", () => { st.view = null; draw(); });
  $("editor-name").addEventListener("input", () => { if (setName(st.ed, $("editor-name").value)) changed(); });
  const resizeMap = () => {
    const width = Number($("editor-width").value), height = Number($("editor-height").value);
    if (setSize(st.ed, width, height)) st.view = null;
    changed();
    const note = sizeNote(width, height);
    if (note) limit(note);
  };
  $("editor-width").addEventListener("change", resizeMap);
  $("editor-height").addEventListener("change", resizeMap);
  const resizePart = () => { resizeSelection(st.ed, Number($("editor-w").value), Number($("editor-h").value)); changed(); };
  $("editor-w").addEventListener("change", resizePart);
  $("editor-h").addEventListener("change", resizePart);

  doc.addEventListener("keydown", (ev) => {
    if (!st.shown || /^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName || "") || ev.target.closest?.("dialog")) return; // a dialog's keys are its own
    const key = ev.key.toLowerCase(), mod = ev.ctrlKey || ev.metaKey;
    let done = null;
    if (mod && key === "z") done = ev.shiftKey ? redo(st.ed) : undo(st.ed);
    else if (mod && key === "y") done = redo(st.ed);
    else if (key === "delete" || key === "backspace") done = deleteSelection(st.ed);
    else if (key === "q") done = rotateSelection(st.ed, 1);
    else if (key === "e") done = rotateSelection(st.ed, -1);
    if (done === null) return;
    ev.preventDefault();
    if (done) changed();
  });

  $("editor-test").addEventListener("click", async () => {
    info("Loading the map");
    try {
      const { ok, body } = await postJson(win, "/api/custom/load", { document: toDocument(st.ed), driver: $("editor-driver").value });
      if (!ok) {
        showErrors(body.errors || []);
        info(body.errors && body.errors.length ? "The map has problems; they are marked in red." : body.error || "Could not load the map.", true);
        draw();
        return;
      }
      info("");
      if (st.sceneId !== body.scene_id) refreshModels(body.scene_id); // an edited map has a new hash, so new marks
      win.dispatchEvent(new CustomEvent("synthax:adopt", { detail: body }));
      win.location.hash = "#/car";
    } catch (err) {
      info(String(err.message || err), true);
    }
  });

  // Train a bot: a valid map goes to the training dialog (trainview.js), which saves it and starts.
  $("editor-train").addEventListener("click", async () => {
    info("Checking the map");
    try {
      const document = toDocument(st.ed);
      const { ok, body } = await postJson(win, "/api/custom/validate", document);
      if (!ok) { info(body.error || "Could not check the map.", true); return; }
      showErrors(body.errors);
      draw();
      if (!body.valid) { info("The map has problems, marked in red and listed below. Fix them, then press Train a bot again.", true); return; }
      info("");
      win.dispatchEvent(new CustomEvent("synthax:train-open", { detail: { document } }));
    } catch (err) {
      info(String(err.message || err), true);
    }
  });

  // The map check: a plain warning while the chosen model was trained on another map (it is still allowed).
  function showDriverWarning() {
    const text = mapWarning(st.options || [], $("editor-driver").value);
    $("editor-driver-warn").textContent = text;
    $("editor-driver-warn").hidden = !text;
  }
  $("editor-driver").addEventListener("change", showDriverWarning);

  // Every custom map gives the same observation, so one custom scene tells which models fit them all.
  // The marks say which of them were trained on the map just tested.
  async function refreshModels(sceneId) {
    st.sceneId = sceneId;
    try {
      const { models } = await getJson(win, "/api/models?scene=" + encodeURIComponent(sceneId));
      st.options = driverOptions(models, mapContext(sceneId));
      fillSelect(doc, $("editor-driver"), st.options);
      $("editor-driver-hint").textContent = st.options.length > 2 ? "" : "No loaded model fits custom maps yet.";
      showDriverWarning();
    } catch (err) {
      $("editor-driver-hint").textContent = "Could not list the models: " + err.message;
    }
  }

  async function refreshSaved() {
    try {
      const { maps } = await getJson(win, "/api/custom/saved");
      fillSelect(doc, $("editor-saved"), maps.map((m) => ({ value: m.file, label: m.name || m.file })));
      $("editor-open").disabled = !maps.length;
    } catch (err) {
      info("Could not list the saved maps: " + err.message, true);
    }
  }

  $("editor-save").addEventListener("click", async () => {
    try {
      const { ok, body } = await postJson(win, "/api/custom/saved", toDocument(st.ed));
      showErrors(ok ? [] : body.errors || []);
      info(ok ? `Saved as ${body.file}` : body.error || "Could not save the map.", !ok);
      draw();
      if (ok) {
        await refreshSaved();
        $("editor-saved").value = body.file;
      }
    } catch (err) {
      info(String(err.message || err), true);
    }
  });

  $("editor-open").addEventListener("click", async () => {
    const file = $("editor-saved").value;
    if (!file) return;
    try {
      const { document: map } = await getJson(win, "/api/custom/saved?file=" + encodeURIComponent(file));
      load(st.ed, map);
      st.view = null;
      changed();
      info(`Opened ${file}`);
    } catch (err) {
      info(String(err.message || err), true);
    }
  });

  for (const p of PRESETS) {
    const b = doc.createElement("button"), title = doc.createElement("strong"), text = doc.createElement("span");
    b.type = "button";
    b.className = "card";
    title.textContent = p.title;
    text.textContent = p.text;
    b.append(title, text);
    b.addEventListener("click", () => {
      load(st.ed, p.doc);
      st.view = null;
      changed();
      info(`Opened the ${p.title} example. Press Test it to watch the path follower drive it.`);
    });
    $("editor-presets").appendChild(b);
  }

  win.addEventListener("resize", () => { if (st.shown) draw(); });
  useTool("select");
  fillSelect(doc, $("editor-driver"), driverOptions([]));
  return {
    enter() { st.shown = true; changed(false); refreshSaved(); },
    leave() { st.shown = false; },
  };
}
