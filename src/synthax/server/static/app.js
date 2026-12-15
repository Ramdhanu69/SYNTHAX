"use strict";
// Synthax live client: a top-down 2D canvas view of a session streamed from the server.
// No libraries; everything talks to the same-origin JSON API.

const TRAIL = 60; // poses kept per vehicle

const state = { scene: null, frame: null, sid: null, stream: null, trails: new Map(), view: null, bots: [] };
const canvas = document.getElementById("view");
const ctx = canvas.getContext("2d");

function css(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function setStatus(text, isError) {
  const el = document.getElementById("status");
  el.textContent = text;
  el.classList.toggle("error", Boolean(isError));
}

async function api(method, path, body) {
  const init = { method, headers: {} };
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const resp = await fetch(path, init);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.error || resp.status + " " + resp.statusText);
  return data;
}

// ------------------------------------------------------------------ view

function fit() {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = Math.max(1, Math.round(w * dpr));
  canvas.height = Math.max(1, Math.round(h * dpr));
  if (!state.scene) return;
  const b = state.scene.bounds, m = 0.6; // metres of margin around the bounds
  const sw = b.max[0] - b.min[0] + 2 * m, sh = b.max[1] - b.min[1] + 2 * m;
  const scale = Math.min(canvas.width / sw, canvas.height / sh);
  state.view = {
    scale,
    ox: (canvas.width - sw * scale) / 2 - (b.min[0] - m) * scale,
    oy: (canvas.height + sh * scale) / 2 + (b.min[1] - m) * scale,
  };
}

function toScreen(x, y) {
  const v = state.view;
  return [v.ox + x * v.scale, v.oy - y * v.scale];
}

function box(cx, cy, hx, hy, yaw, fill, stroke) {
  const [sx, sy] = toScreen(cx, cy), s = state.view.scale;
  ctx.save();
  ctx.translate(sx, sy);
  ctx.rotate(-yaw);
  ctx.fillStyle = fill;
  ctx.fillRect(-hx * s, -hy * s, 2 * hx * s, 2 * hy * s);
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = Math.max(1, s * 0.02);
    ctx.strokeRect(-hx * s, -hy * s, 2 * hx * s, 2 * hy * s);
  }
  ctx.restore();
}

function polyline(points, color, width, dash) {
  if (points.length < 2) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.setLineDash(dash || []);
  ctx.beginPath();
  points.forEach(([x, y], i) => {
    const [sx, sy] = toScreen(x, y);
    if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
  });
  ctx.stroke();
  ctx.restore();
}

function drawScene() {
  const scene = state.scene, s = state.view.scale;
  const b = scene.bounds;
  const [x0, y0] = toScreen(b.min[0], b.max[1]);
  ctx.fillStyle = css("--floor");
  ctx.fillRect(x0, y0, (b.max[0] - b.min[0]) * s, (b.max[1] - b.min[1]) * s);
  for (const p of scene.paths) {
    if (p.kind === "lane") polyline(p.points, css("--lane"), Math.max(1, p.width * s * 0.15), [6, 6]);
    else polyline(p.points, css("--route"), Math.max(2, s * 0.05), [10, 6]);
  }
  for (const o of scene.obstacles) {
    const fill = o.tag === "boundary" ? css("--wall") : css("--obstacle");
    if (o.shape === "cylinder") {
      const [cx, cy] = toScreen(o.center[0], o.center[1]);
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.arc(cx, cy, o.radius * s, 0, 2 * Math.PI);
      ctx.fill();
    } else {
      box(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1], o.yaw, fill);
    }
  }
}

function drawFrame(frame) {
  const s = state.view.scale;
  const [gx, gy] = toScreen(frame.goal.position[0], frame.goal.position[1]);
  ctx.strokeStyle = css("--goal");
  ctx.lineWidth = Math.max(2, s * 0.04);
  ctx.beginPath();
  ctx.arc(gx, gy, frame.goal.radius * s, 0, 2 * Math.PI);
  ctx.stroke();
  ctx.lineWidth = 1;
  ctx.strokeStyle = css("--ray");
  ctx.beginPath();
  for (const [x0, y0, x1, y1] of frame.lidar) {
    const a = toScreen(x0, y0), b = toScreen(x1, y1);
    ctx.moveTo(a[0], a[1]);
    ctx.lineTo(b[0], b[1]);
  }
  ctx.stroke();
  for (const v of frame.vehicles) {
    if (!v.active) continue;
    const color = v.kind === "ego" ? css("--ego") : css("--actor");
    polyline(state.trails.get(v.id) || [], color + "66", Math.max(1, s * 0.03));
  }
  for (const v of frame.vehicles) {
    if (!v.active) continue;
    const [x, y, yaw] = v.pose, [hx, hy] = v.size;
    const hit = frame.hud.collided_with && (v.kind === "ego" || frame.hud.collided_with === v.id);
    box(x, y, hx, hy, yaw, v.kind === "ego" ? css("--ego") : css("--actor"), hit ? css("--hit") : null);
    const [sx, sy] = toScreen(x, y), [tx, ty] = toScreen(x + hx * Math.cos(yaw), y + hx * Math.sin(yaw));
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = Math.max(1.5, s * 0.03);
    ctx.beginPath();
    ctx.moveTo(sx, sy);
    ctx.lineTo(tx, ty);
    ctx.stroke();
  }
}

function render() {
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  if (!state.scene || !state.view) return;
  if (builder.active) return drawBuilder();
  drawScene();
  if (state.replaying) return drawFrame(state.replayFrame);
  if (state.frame) drawFrame(state.frame);
}

function addToTrails(frame) {
  for (const v of frame.vehicles) {
    if (!v.active) { state.trails.delete(v.id); continue; }
    const trail = state.trails.get(v.id) || [];
    trail.push([v.pose[0], v.pose[1]]);
    if (trail.length > TRAIL) trail.shift();
    state.trails.set(v.id, trail);
  }
}

function showFrame(frame) {
  if (state.frame && frame.step < state.frame.step && !state.replaying) state.trails.clear(); // a reset
  state.frame = frame;
  if (!state.replaying) addToTrails(frame);
  updateHud(frame);
  if (frame.driver_error) setStatus("the model stopped: " + frame.driver_error, true);
  requestAnimationFrame(render);
  window.dispatchEvent(new CustomEvent("synthax:frame", { detail: frame }));
}

// Keyboard commands from the demo view (static/js/viewmode.js) for the live session.
window.addEventListener("synthax:command", (ev) => {
  const c = ev.detail.command;
  if (c === "play") control({ cmd: "play" });
  else if (c === "pause") control({ cmd: "pause" });
  else if (c === "toggle-play") control({ cmd: state.frame && state.frame.running ? "pause" : "play" });
  else if (c === "step-forward") control({ cmd: "step", n: 1 });
  else if (c === "reset") control({ cmd: "reset" });
  else if (c === "attempt") attempt(ev.detail.seed);
  else if (c === "faster" || c === "slower") {
    const s = $("speed"), v = Math.max(0, Math.min(SPEEDS.length - 1, Number(s.value) + (c === "faster" ? 1 : -1)));
    if (v !== Number(s.value)) { s.value = String(v); s.dispatchEvent(new Event("input")); }
  } else if (c === "step-back") setStatus("stepping back works in replays");
});

// Demo mode (static/js/demo.js) asks for its playlist sessions through the scenario form.
window.addEventListener("synthax:load", (ev) => {
  const req = ev.detail;
  $("scene-select").value = req.scene;
  $("seed").value = String(req.seed);
  $("traffic-level").value = String(req.params.traffic_level);
  $("traffic-level").disabled = false;
  $("driver").value = req.driver;
  $("policy-row").hidden = true;
  load();
});

// The bots panel (static/js/shell.js) sets the extra junction bots' drivers; a junction
// session loads again with them. Loads run one after another, so the last list wins.
let botsLoading = Promise.resolve();
window.addEventListener("synthax:bots", (ev) => {
  state.bots = ev.detail;
  botsLoading = botsLoading.then(() => (state.sid && selectedScene() && selectedScene().id === "junction" ? load() : null));
});

// The map editor (static/js/editorview.js) hands over the session of a custom map, to play.
window.addEventListener("synthax:adopt", async (ev) => {
  const view = ev.detail;
  try {
    await refreshScenes(view.scene_id);
    if ([...$("driver").options].some((o) => o.value === view.frame.driver)) $("driver").value = view.frame.driver;
    await adoptSession(view);
    await control({ cmd: "speed", value: SPEEDS[Number($("speed").value)] });
    await control({ cmd: "play" });
  } catch (err) {
    setStatus(err.message, true);
  }
});

// The demo view (static/js/demoview.js) draws the same session from these events.
window.addEventListener("synthax:ready", () => {
  if (state.sid && state.scene) window.dispatchEvent(new CustomEvent("synthax:scene", { detail: state.scene }));
  if (state.frame) window.dispatchEvent(new CustomEvent("synthax:frame", { detail: state.frame }));
});

// --------------------------------------------------------------- session

function openStream() {
  if (state.stream) state.stream.close();
  const es = new EventSource("/api/sessions/" + state.sid + "/stream");
  es.addEventListener("frame", (ev) => showFrame(JSON.parse(ev.data)));
  es.addEventListener("end", () => { es.close(); setStatus("session ended", true); });
  // The browser retries a dropped stream by itself (shell.js says so after a while). It gives
  // up (CLOSED) when the session is gone, for example after the app restarted: load a new one.
  es.onerror = () => {
    if (state.stream !== es) return;
    streamHealth(false);
    if (es.readyState === EventSource.CLOSED) setTimeout(() => { if (state.stream === es) load(); }, RELOAD_DELAY);
  };
  es.onopen = () => { streamHealth(true); setStatus("live"); };
  state.stream = es;
}

const RELOAD_DELAY = 2000; // ms before a stream the browser gave up on loads a new session

function streamHealth(ok) {
  window.dispatchEvent(new CustomEvent("synthax:stream", { detail: { ok } }));
}

async function dropSession() {
  // Close the stream first, so its "end" for the session we delete is not shown as an error.
  if (state.stream) { state.stream.close(); state.stream = null; }
  if (state.sid) {
    const old = state.sid;
    state.sid = null;
    await api("DELETE", "/api/sessions/" + old).catch(() => {});
  }
}

async function startSession(request) {
  await dropSession();
  return adoptSession(await api("POST", "/api/sessions", request));
}

// Show a session that already exists (a view from POST /api/sessions or /api/custom/load).
async function adoptSession(view) {
  await dropSession();
  state.sid = view.id;
  state.scene = view.scene;
  builder.saved = view.scene;
  state.trails.clear();
  fit();
  window.dispatchEvent(new CustomEvent("synthax:scene", { detail: view.scene }));
  showFrame(view.frame);
  openStream();
  return view;
}

window.addEventListener("resize", () => { fit(); render(); });
window.addEventListener("pagehide", () => {
  if (state.sid) fetch("/api/sessions/" + state.sid, { method: "DELETE", keepalive: true });
});

// -------------------------------------------------------------- controls

const SPEEDS = [0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 20];
const $ = (id) => document.getElementById(id);
let scenes = [];

function fmt(x, digits, unit) {
  return x === null || x === undefined ? "-" : x.toFixed(digits) + (unit || "");
}

function updateHud(frame) {
  const h = frame.hud;
  $("hud-time").textContent = fmt(h.time, 2, " s");
  $("hud-steps").textContent = String(h.steps);
  $("hud-speed").textContent = fmt(h.speed, 2, " m/s");
  $("hud-goal").textContent = fmt(h.goal_distance, 2, " m");
  $("hud-clearance").textContent = fmt(h.clearance, 2, " m");
  $("hud-min-clearance").textContent = fmt(h.min_clearance, 2, " m");
  $("hud-return").textContent = fmt(h.return, 2);
  $("hud-collided").textContent = h.collided_with || "-";
  $("hud-outcome").textContent = h.success ? "goal" : h.collided_with ? "collision" : frame.done ? "time out" : frame.running ? "running" : "paused";
}

function selectedScene() {
  return scenes.find((e) => e.id === $("scene-select").value);
}

function driverName() {
  const d = $("driver").value;
  return d === "policy" ? "policy:" + $("policy-path").value.trim() : d;
}

function seedValue() {
  const n = Number($("seed").value);
  if (!Number.isInteger(n) || n < 0 || n > 2147483647) throw new Error("seed must be a whole number 0 to 2147483647");
  return n;
}

function sessionRequest() {
  const entry = selectedScene();
  const req = { scene: entry.id, seed: seedValue(), driver: driverName() };
  if (entry.id === "junction") {
    req.params = { seed: req.seed, traffic_level: Number($("traffic-level").value) };
    if (state.bots.length) req.params.extra_bots = state.bots;
  }
  else if (entry.id === "level") req.params = { seed: req.seed };
  return req;
}

async function control(command) {
  if (!state.sid) return false;
  try {
    const { frame } = await api("POST", "/api/sessions/" + state.sid + "/control", command);
    showFrame(frame);
    if (!frame.driver_error) setStatus("live");
    return true;
  } catch (err) {
    setStatus(err.message, true);
    return false;
  }
}

// Keep trying (static/js/tryingview.js): the next attempt is the next seed, then play. If it cannot
// start, the loop is told, so it stops and the error stays on screen.
async function attempt(seed) {
  const started = (await control({ cmd: "seed", seed })) && (await control({ cmd: "play" }));
  if (!started) window.dispatchEvent(new CustomEvent("synthax:attempt-failed"));
}

async function load() {
  try {
    setStatus("loading");
    await startSession(sessionRequest());
    await control({ cmd: "speed", value: SPEEDS[Number($("speed").value)] });
  } catch (err) {
    setStatus(err.message, true);
  }
}

function fillScenes(selectId) {
  const select = $("scene-select");
  select.textContent = "";
  for (const e of scenes) {
    const opt = document.createElement("option");
    opt.value = e.id;
    opt.textContent = e.error ? e.id + " (invalid)" : e.kind === "generator" ? e.id + " (generator)" : e.name || e.id;
    opt.disabled = Boolean(e.error);
    select.appendChild(opt);
  }
  if (selectId) select.value = selectId;
  $("traffic-level").disabled = select.value !== "junction";
}

async function refreshScenes(selectId) {
  scenes = (await api("GET", "/api/scenes")).scenes;
  fillScenes(selectId || (scenes.find((e) => e.id === "junction") || scenes.find((e) => !e.error) || {}).id);
}

function initControls() {
  $("scene-select").addEventListener("change", () => { $("traffic-level").disabled = $("scene-select").value !== "junction"; });
  $("driver").addEventListener("change", () => { $("policy-row").hidden = $("driver").value !== "policy"; });
  $("start").addEventListener("click", load);
  $("play").addEventListener("click", () => control({ cmd: "play" }));
  $("pause").addEventListener("click", () => control({ cmd: "pause" }));
  $("step").addEventListener("click", () => control({ cmd: "step", n: 1 }));
  $("reset").addEventListener("click", () => control({ cmd: "reset" }));
  $("speed").addEventListener("input", () => {
    const v = SPEEDS[Number($("speed").value)];
    $("speed-value").textContent = v + "x";
    control({ cmd: "speed", value: v });
  });
  $("seed").addEventListener("change", () => {
    try { control({ cmd: "seed", seed: seedValue() }); } catch (err) { setStatus(err.message, true); }
  });
  $("traffic-level").addEventListener("change", () => control({ cmd: "traffic_level", level: Number($("traffic-level").value) }));
  $("driver").addEventListener("change", () => { if ($("driver").value !== "policy") control({ cmd: "driver", name: driverName() }); });
  $("policy-path").addEventListener("change", () => control({ cmd: "driver", name: driverName() }));
}

// --------------------------------------------------------------- builder
// Draw a scene by hand: drag boxes, place the start and the goal, export or run it.

/* scene-template */
const SCENE_TEMPLATE = {
  "format": "synthax-scene", "version": 1, "name": "built", "description": "Drawn in the live client.",
  "bounds": {"min": [-5.0, -5.0], "max": [5.0, 5.0], "walls": true},
  "obstacles": [],
  "ego": {"vehicle": {"type": "diffdrive", "params": {}}, "pose": [-4.0, 0.0, 0.0], "goal": {"position": [4.0, 0.0], "radius": 0.4}},
  "actors": [], "paths": [], "metadata": {}
};
/* end scene-template */

const builder = { active: false, scene: null, drag: null, saved: null, next: 1 };
const r3 = (x) => Math.round(x * 1000) / 1000;

function newBuilderScene(width, height) {
  const scene = JSON.parse(JSON.stringify(SCENE_TEMPLATE));
  const hw = width / 2, hh = height / 2;
  scene.bounds.min = [-hw, -hh];
  scene.bounds.max = [hw, hh];
  scene.ego.pose = [r3(-hw + 1), 0, 0];
  scene.ego.goal.position = [r3(hw - 1), 0];
  return scene;
}

function builderPayload() {
  const sc = builder.scene, t = 0.3;
  const [x0, y0] = sc.bounds.min, [x1, y1] = sc.bounds.max;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, hw = (x1 - x0) / 2, hh = (y1 - y0) / 2;
  const wall = (c, h) => ({ shape: "box", center: c, half_extents: h, yaw: 0, tag: "boundary" });
  const walls = sc.bounds.walls ? [wall([cx, y1 + t / 2], [hw + t, t / 2]), wall([cx, y0 - t / 2], [hw + t, t / 2]),
    wall([x1 + t / 2, cy], [t / 2, hh + t]), wall([x0 - t / 2, cy], [t / 2, hh + t])] : [];
  return { name: sc.name, bounds: sc.bounds, obstacles: walls.concat(sc.obstacles || []), paths: sc.paths || [] };
}

function toWorld(ev) {
  const dpr = window.devicePixelRatio || 1, v = state.view;
  return [(ev.offsetX * dpr - v.ox) / v.scale, (v.oy - ev.offsetY * dpr) / v.scale];
}

function clampToBounds([x, y]) {
  const b = builder.scene.bounds;
  return [Math.min(Math.max(x, b.min[0]), b.max[0]), Math.min(Math.max(y, b.min[1]), b.max[1])];
}

function faceGoal() {
  const [x, y] = builder.scene.ego.pose, [gx, gy] = builder.scene.ego.goal.position;
  builder.scene.ego.pose[2] = r3(Math.atan2(gy - y, gx - x));
}

function drawBuilder() {
  drawScene();
  const sc = builder.scene, s = state.view.scale;
  const [gx, gy] = toScreen(sc.ego.goal.position[0], sc.ego.goal.position[1]);
  ctx.strokeStyle = css("--goal");
  ctx.lineWidth = Math.max(2, s * 0.04);
  ctx.beginPath();
  ctx.arc(gx, gy, sc.ego.goal.radius * s, 0, 2 * Math.PI);
  ctx.stroke();
  const [x, y, yaw] = sc.ego.pose;
  box(x, y, 0.2, 0.15, yaw, css("--ego"));
  if (builder.drag) {
    const [ax, ay] = toScreen(builder.drag.a[0], builder.drag.a[1]), [bx, by] = toScreen(builder.drag.b[0], builder.drag.b[1]);
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = css("--accent");
    ctx.strokeRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
    ctx.setLineDash([]);
  }
}

function refreshBuilderView() {
  state.scene = builderPayload();
  fit();
  render();
}

function setBuildMode(on) {
  builder.active = on;
  canvas.classList.toggle("building", on);
  if (on) {
    builder.saved = state.scene;
    if (!builder.scene) builder.scene = newBuilderScene(Number($("build-width").value), Number($("build-height").value));
    refreshBuilderView();
  } else {
    state.scene = builder.saved;
    fit();
    render();
  }
}

function onPointerDown(ev) {
  if (!builder.active) return;
  const p = clampToBounds(toWorld(ev)), sc = builder.scene, tool = $("build-tool").value;
  if (tool === "box") {
    builder.drag = { a: p, b: p };
    canvas.setPointerCapture(ev.pointerId);
  } else if (tool === "start") {
    sc.ego.pose = [r3(p[0]), r3(p[1]), 0];
    faceGoal();
  } else if (tool === "goal") {
    sc.ego.goal.position = [r3(p[0]), r3(p[1])];
    faceGoal();
  } else {
    sc.obstacles = sc.obstacles.filter((o) => !(Math.abs(p[0] - o.center[0]) <= o.half_extents[0] && Math.abs(p[1] - o.center[1]) <= o.half_extents[1]));
  }
  refreshBuilderView();
}

function onPointerMove(ev) {
  if (!builder.active || !builder.drag) return;
  builder.drag.b = clampToBounds(toWorld(ev));
  render();
}

function onPointerUp() {
  if (!builder.active || !builder.drag) return;
  const { a, b } = builder.drag;
  builder.drag = null;
  const hx = Math.abs(b[0] - a[0]) / 2, hy = Math.abs(b[1] - a[1]) / 2;
  if (hx >= 0.025 && hy >= 0.025) {
    const ids = new Set(builder.scene.obstacles.map((o) => o.id));
    while (ids.has("b" + builder.next)) builder.next += 1;
    builder.scene.obstacles.push({ id: "b" + builder.next, shape: "box", center: [r3((a[0] + b[0]) / 2), r3((a[1] + b[1]) / 2)],
      half_extents: [r3(hx), r3(hy)], yaw: 0, height: 0.5, tag: "builder" });
  }
  refreshBuilderView();
}

function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function readFile(input, asDataUrl) {
  return new Promise((resolve, reject) => {
    const file = input.files && input.files[0];
    if (!file) return reject(new Error("choose a file first"));
    if (file.size > 1500000) return reject(new Error("the file is larger than 1.5 MB"));
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    if (asDataUrl) reader.readAsDataURL(file); else reader.readAsText(file);
  });
}

async function runUpload(body) {
  const up = await api("POST", "/api/scenes", body);
  if (builder.active) { $("build-mode").checked = false; setBuildMode(false); }
  await refreshScenes(up.id);
  await load();
}

function guard(fn) {
  return async () => { try { await fn(); } catch (err) { setStatus(err.message, true); } };
}

function openBuilder() {
  if (!builder.active) { $("build-mode").checked = true; setBuildMode(true); } else refreshBuilderView();
}

function initBuilder() {
  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerup", onPointerUp);
  $("build-mode").addEventListener("change", () => setBuildMode($("build-mode").checked));
  $("build-new").addEventListener("click", () => {
    builder.scene = newBuilderScene(Number($("build-width").value), Number($("build-height").value));
    openBuilder();
  });
  $("build-export").addEventListener("click", () => {
    if (!builder.scene) return setStatus("nothing built yet", true);
    download((builder.scene.name || "scene") + ".json", JSON.stringify(builder.scene, null, 2));
  });
  $("build-import").addEventListener("change", guard(async () => {
    const scene = JSON.parse(await readFile($("build-import"), false));
    if (!scene || scene.format !== "synthax-scene" || !scene.bounds || !scene.ego) throw new Error("not a synthax scene file");
    scene.obstacles = scene.obstacles || [];
    builder.scene = scene;
    openBuilder();
  }));
  $("build-run").addEventListener("click", guard(async () => {
    if (!builder.scene) throw new Error("nothing built yet");
    await runUpload({ scene: builder.scene });
  }));
  $("image-upload").addEventListener("click", guard(async () => {
    const dataUrl = await readFile($("image-file"), true);
    const b64 = String(dataUrl).split(",")[1] || "";
    const file = $("image-file").files[0];
    await runUpload({ png_base64: b64, width_m: Number($("image-width").value), invert: $("image-invert").checked,
      name: file.name.replace(/[.]png$/i, "").slice(0, 100) });
  }));
}

// ---------------------------------------------------------------- replay
// Play a trace file (synthax.sim.trace format) back over the current scene.

const replay = { trace: null, index: 0, timer: null };

function checkTrace(t) {
  if (!t || typeof t !== "object" || Array.isArray(t)) throw new Error("a trace is a JSON object");
  const keys = Object.keys(t).sort().join(",");
  if (keys !== "dt,frames,scene") throw new Error("not a trace: expected the keys scene, dt and frames");
  if (!(t.dt > 0) || !Array.isArray(t.frames) || t.frames.length === 0) throw new Error("the trace has no frames");
  for (const f of t.frames) if (!f || typeof f.poses !== "object" || !f.poses.ego) throw new Error("a trace frame has no ego pose");
  return t;
}

function traceFrame(f) {
  // A trace frame keeps poses and events only; sizes come from the live frame when ids match.
  const sizes = new Map(((state.frame && state.frame.vehicles) || []).map((v) => [v.id, v.size]));
  const vehicles = Object.entries(f.poses).map(([id, pose]) => ({
    id, kind: id === "ego" ? "ego" : "actor", pose, size: sizes.get(id) || [0.2, 0.15], active: Math.abs(pose[0]) < 900,
  }));
  const hit = f.events.find((e) => e.type === "collision");
  return {
    step: f.step, vehicles, lidar: [], done: false, running: true,
    goal: (state.frame && state.frame.goal) || { position: f.poses.ego.slice(0, 2), radius: 0 },
    hud: { collided_with: hit ? hit.with : null },
  };
}

function stopReplay(message) {
  if (replay.timer) clearInterval(replay.timer);
  replay.timer = null;
  state.replaying = false;
  state.trails.clear();
  $("trace-info").textContent = message || "";
  render();
}

function startReplay() {
  if (!replay.trace) throw new Error("choose a trace file first");
  if (builder.active) { $("build-mode").checked = false; setBuildMode(false); }
  stopReplay();
  const t = replay.trace;
  const sceneName = state.scene && state.scene.name;
  state.replayFrame = traceFrame(t.frames[0]);
  state.replaying = true;
  state.trails.clear();
  replay.index = 0;
  const speed = SPEEDS[Number($("speed").value)];
  replay.timer = setInterval(() => {
    if (replay.index >= t.frames.length) return stopReplay("replayed " + t.frames.length + " frames of " + t.scene);
    const f = traceFrame(t.frames[replay.index++]);
    addToTrails(f);
    state.replayFrame = f;
    $("trace-info").textContent = "step " + f.step + " of " + (t.frames.length - 1) + (t.scene !== sceneName ? " (trace of " + t.scene + ")" : "");
    render();
  }, Math.max(10, (t.dt * 1000) / speed));
}

function initReplay() {
  $("trace-download").addEventListener("click", () => {
    if (!state.sid) return setStatus("no session", true);
    const a = document.createElement("a");
    a.href = "/api/sessions/" + state.sid + "/trace";
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  });
  $("trace-file").addEventListener("change", guard(async () => {
    replay.trace = checkTrace(JSON.parse(await readFile($("trace-file"), false)));
    $("trace-info").textContent = replay.trace.frames.length + " frames of " + replay.trace.scene;
  }));
  $("trace-play").addEventListener("click", guard(async () => {
    if ($("view-kind").value !== "demo") return startReplay();
    if (!replay.trace) throw new Error("choose a trace file first");
    window.dispatchEvent(new CustomEvent("synthax:trace", { detail: replay.trace }));
  }));
  $("trace-episode").addEventListener("click", guard(async () => {
    if (!state.sid) throw new Error("no session");
    const trace = checkTrace(await api("GET", "/api/sessions/" + state.sid + "/trace"));
    if ($("view-kind").value !== "demo") { $("view-kind").value = "demo"; $("view-kind").dispatchEvent(new Event("change")); }
    window.dispatchEvent(new CustomEvent("synthax:trace", { detail: trace }));
  }));
  $("trace-stop").addEventListener("click", () => stopReplay());
}

async function boot() {
  initControls();
  initBuilder();
  initReplay();
  try {
    await refreshScenes();
    await load();
  } catch (err) {
    setStatus(err.message, true);
  }
}

boot();
