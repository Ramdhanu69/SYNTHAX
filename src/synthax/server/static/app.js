"use strict";
// Synthax live client: a top-down 2D canvas view of a session streamed from the server.
// No libraries; everything talks to the same-origin JSON API.

const TRAIL = 60; // poses kept per vehicle

const state = { scene: null, frame: null, sid: null, stream: null, trails: new Map(), view: null };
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
  drawScene();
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
  if (state.frame && frame.step < state.frame.step) state.trails.clear(); // a reset
  state.frame = frame;
  addToTrails(frame);
  requestAnimationFrame(render);
}

// --------------------------------------------------------------- session

function openStream() {
  if (state.stream) state.stream.close();
  const es = new EventSource("/api/sessions/" + state.sid + "/stream");
  es.addEventListener("frame", (ev) => showFrame(JSON.parse(ev.data)));
  es.addEventListener("end", () => { es.close(); setStatus("session ended", true); });
  es.onerror = () => setStatus("stream interrupted; retrying", true);
  es.onopen = () => setStatus("live");
  state.stream = es;
}

async function startSession(request) {
  if (state.sid) {
    const old = state.sid;
    state.sid = null;
    await api("DELETE", "/api/sessions/" + old).catch(() => {});
  }
  const view = await api("POST", "/api/sessions", request);
  state.sid = view.id;
  state.scene = view.scene;
  state.trails.clear();
  fit();
  showFrame(view.frame);
  openStream();
  return view;
}

window.addEventListener("resize", () => { fit(); render(); });
window.addEventListener("pagehide", () => {
  if (state.sid) fetch("/api/sessions/" + state.sid, { method: "DELETE", keepalive: true });
});

async function boot() {
  try {
    const { scenes } = await api("GET", "/api/scenes");
    const first = scenes.find((e) => !e.error);
    await startSession({ scene: first.id });
  } catch (err) {
    setStatus(err.message, true);
  }
}

boot();
