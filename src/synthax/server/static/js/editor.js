// The custom map editor's model: an editor document (see synthax/scene/custom.py), the
// selection, and operations with undo and redo, grid snapping and bounds checks. Pure.
//
// Document: { name, size: [w, h], obstacles: [{ kind, x, y, w, h, yaw }], start: [x, y, yaw],
// goal: [x, y], route: [[x, y]], bots: [{ start, route }] }; metres and radians, the map
// spans [0, w] x [0, h]. A selection is { type: "obstacle" | "waypoint" | "start" | "goal",
// index } or null. Every operation returns true when it changed the document.

export const GRID = 0.25; // m between snap points
export const ROTATE_STEP = Math.PI / 12; // rad, 15 degrees
export const LIMITS = { minSize: 4, maxSize: 30, minPart: 0.05, maxPart: 20, maxObstacles: 60, maxRoute: 50 };
export const KINDS = { box: { w: 1, h: 1 }, wall: { w: 2, h: 0.2 }, cone: { w: 0.2, h: 0.2 } };
// What to tell the user when an edit does nothing because the document is full.
export const FULL = {
  obstacles: `This map already has ${LIMITS.maxObstacles} objects, the most it can hold. Delete one to add another.`,
  route: `The route already has ${LIMITS.maxRoute} waypoints, the most it can hold. Delete one to add another.`,
};
const MAX_UNDO = 100;
const PICK = 0.3; // m: a point this close to a waypoint, the start or the goal picks it

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const round = (v) => Math.round(v * 1e6) / 1e6; // keeps snapped values free of float noise
const copy = (doc) => JSON.parse(JSON.stringify(doc));

export function snap(v, grid = GRID) {
  return round(Math.round(v / grid) * grid);
}

export function newMap(width = 12, height = 8) {
  return { name: "", size: [width, height], obstacles: [], start: [1, height / 2, 0], goal: [width - 1, height / 2], route: [], bots: [] };
}

export function makeEditor(doc = newMap()) {
  return { doc: copy(doc), selection: null, undo: [], redo: [], group: null };
}

// The document to send to the server (a copy).
export function toDocument(ed) {
  return copy(ed.doc);
}

// Save the state before a change. Calls with the same non-null group (one drag) save once.
function record(ed, group = null) {
  if (group !== null && group === ed.group) return;
  ed.group = group;
  ed.undo.push({ doc: copy(ed.doc), selection: ed.selection });
  if (ed.undo.length > MAX_UNDO) ed.undo.shift();
  ed.redo = [];
}

export function undo(ed) {
  const prev = ed.undo.pop();
  if (!prev) return false;
  ed.redo.push({ doc: copy(ed.doc), selection: ed.selection });
  Object.assign(ed, { doc: prev.doc, selection: prev.selection, group: null });
  return true;
}

export function redo(ed) {
  const next = ed.redo.pop();
  if (!next) return false;
  ed.undo.push({ doc: copy(ed.doc), selection: ed.selection });
  Object.assign(ed, { doc: next.doc, selection: next.selection, group: null });
  return true;
}

// Replace the document (opening a saved map or a preset); undo brings the old one back.
export function load(ed, doc) {
  record(ed);
  ed.doc = { ...newMap(), ...copy(doc) };
  ed.selection = null;
  return true;
}

// Half the axis-aligned extent of a rotated w x h box.
function reach(o) {
  const c = Math.abs(Math.cos(o.yaw)), s = Math.abs(Math.sin(o.yaw));
  return [(o.w * c + o.h * s) / 2, (o.w * s + o.h * c) / 2];
}

// Move (and if it is too big, shrink) a box so it lies inside the map.
function fitBox(doc, o) {
  const [W, H] = doc.size;
  let [rx, ry] = reach(o);
  if (2 * rx > W || 2 * ry > H) {
    const k = Math.min(W / (2 * rx), H / (2 * ry));
    o.w = Math.max(LIMITS.minPart, Math.floor(o.w * k * 1000) / 1000);
    o.h = Math.max(LIMITS.minPart, Math.floor(o.h * k * 1000) / 1000);
    [rx, ry] = reach(o);
  }
  o.x = round(clamp(o.x, rx, W - rx));
  o.y = round(clamp(o.y, ry, H - ry));
  return o;
}

function fitPoint(doc, x, y) {
  return [round(clamp(x, 0, doc.size[0])), round(clamp(y, 0, doc.size[1]))];
}

export function inBounds(doc, x, y) {
  return x >= 0 && y >= 0 && x <= doc.size[0] && y <= doc.size[1];
}

function insideBox(o, x, y) {
  const c = Math.cos(o.yaw), s = Math.sin(o.yaw), dx = x - o.x, dy = y - o.y;
  return Math.abs(c * dx + s * dy) <= o.w / 2 && Math.abs(-s * dx + c * dy) <= o.h / 2;
}

// What is under a point: waypoints, then the start and goal, then obstacles (top first).
export function hitTest(ed, x, y) {
  const d = ed.doc, near = (p) => Math.hypot(p[0] - x, p[1] - y) <= PICK;
  for (let i = d.route.length - 1; i >= 0; i--) if (near(d.route[i])) return { type: "waypoint", index: i };
  if (near(d.start)) return { type: "start", index: 0 };
  if (near(d.goal)) return { type: "goal", index: 0 };
  for (let i = d.obstacles.length - 1; i >= 0; i--) if (insideBox(d.obstacles[i], x, y)) return { type: "obstacle", index: i };
  return null;
}

export function select(ed, selection) {
  ed.selection = selection;
  ed.group = null;
}

// Sizes snap to the grid, except parts under one grid step (cones), which snap to 5 cm.
function snapPart(v) {
  return clamp(v < GRID ? snap(v, LIMITS.minPart) : snap(v), LIMITS.minPart, LIMITS.maxPart);
}

export function addObstacle(ed, kind, x, y, size = KINDS[kind]) {
  if (!KINDS[kind] || ed.doc.obstacles.length >= LIMITS.maxObstacles) return false;
  record(ed);
  ed.doc.obstacles.push(fitBox(ed.doc, { kind, x: snap(x), y: snap(y), w: snapPart(size.w), h: snapPart(size.h), yaw: 0 }));
  ed.selection = { type: "obstacle", index: ed.doc.obstacles.length - 1 };
  return true;
}

export function setStart(ed, x, y) {
  record(ed);
  ed.doc.start = [...fitPoint(ed.doc, snap(x), snap(y)), ed.doc.start[2]];
  ed.selection = { type: "start", index: 0 };
  return true;
}

export function setGoal(ed, x, y) {
  record(ed);
  ed.doc.goal = fitPoint(ed.doc, snap(x), snap(y));
  ed.selection = { type: "goal", index: 0 };
  return true;
}

export function addWaypoint(ed, x, y) {
  if (ed.doc.route.length >= LIMITS.maxRoute) return false;
  record(ed);
  ed.doc.route.push(fitPoint(ed.doc, snap(x), snap(y)));
  ed.selection = { type: "waypoint", index: ed.doc.route.length - 1 };
  return true;
}

// Move the selection to (x, y), snapped and kept in the map. One drag passes one group.
export function moveSelection(ed, x, y, group = null) {
  const sel = ed.selection, d = ed.doc;
  if (!sel) return false;
  record(ed, group);
  const [px, py] = fitPoint(d, snap(x), snap(y));
  if (sel.type === "obstacle") fitBox(d, Object.assign(d.obstacles[sel.index], { x: px, y: py }));
  else if (sel.type === "waypoint") d.route[sel.index] = [px, py];
  else if (sel.type === "start") d.start = [px, py, d.start[2]];
  else d.goal = [px, py];
  return true;
}

// Set the selected obstacle's size, snapped, within the part limits and the map.
export function resizeSelection(ed, w, h, group = null) {
  const sel = ed.selection;
  if (!sel || sel.type !== "obstacle") return false;
  record(ed, group);
  const o = ed.doc.obstacles[sel.index];
  o.w = snapPart(w);
  o.h = snapPart(h);
  fitBox(ed.doc, o);
  return true;
}

// Turn the selected obstacle, or the start's heading, by a number of ROTATE_STEPs (kept in (-pi, pi]).
export function rotateSelection(ed, steps) {
  const sel = ed.selection;
  if (!sel || (sel.type !== "obstacle" && sel.type !== "start")) return false;
  record(ed);
  const n = Math.round((2 * Math.PI) / ROTATE_STEP);
  const turn = (a) => {
    const k = (((Math.round(a / ROTATE_STEP) + steps) % n) + n) % n;
    return round((k > n / 2 ? k - n : k) * ROTATE_STEP);
  };
  if (sel.type === "start") ed.doc.start[2] = turn(ed.doc.start[2]);
  else {
    const o = ed.doc.obstacles[sel.index];
    o.yaw = turn(o.yaw);
    fitBox(ed.doc, o);
  }
  return true;
}

// Delete the selected obstacle or waypoint (the start and the goal stay).
export function deleteSelection(ed) {
  const sel = ed.selection;
  if (!sel || (sel.type !== "obstacle" && sel.type !== "waypoint")) return false;
  record(ed);
  (sel.type === "obstacle" ? ed.doc.obstacles : ed.doc.route).splice(sel.index, 1);
  ed.selection = null;
  return true;
}

// Change the map size (within the limits); everything outside moves back in.
export function setSize(ed, width, height) {
  const w = clamp(snap(width), LIMITS.minSize, LIMITS.maxSize), h = clamp(snap(height), LIMITS.minSize, LIMITS.maxSize);
  if (w === ed.doc.size[0] && h === ed.doc.size[1]) return false;
  record(ed);
  const d = ed.doc;
  d.size = [w, h];
  d.obstacles.forEach((o) => fitBox(d, o));
  d.start = [...fitPoint(d, d.start[0], d.start[1]), d.start[2]];
  d.goal = fitPoint(d, d.goal[0], d.goal[1]);
  d.route = d.route.map((p) => fitPoint(d, p[0], p[1]));
  for (const bot of d.bots) {
    bot.start = [...fitPoint(d, bot.start[0], bot.start[1]), bot.start[2]];
    bot.route = bot.route.map((p) => fitPoint(d, p[0], p[1]));
  }
  return true;
}

// "" when a typed map size is allowed; otherwise why setSize kept it within the limits.
export function sizeNote(width, height) {
  const fine = (v) => v >= LIMITS.minSize && v <= LIMITS.maxSize;
  return fine(width) && fine(height) ? "" : `A map is between ${LIMITS.minSize} and ${LIMITS.maxSize} metres on each side, so the size was kept within that.`;
}

// Rename the map; typing one name is one undo step.
export function setName(ed, name) {
  const text = String(name).slice(0, 64);
  if (text === ed.doc.name) return false;
  record(ed, "name");
  ed.doc.name = text;
  return true;
}
