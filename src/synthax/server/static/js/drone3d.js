// The Drone screen's pseudo-3D picture, from a drone frame (server/drone_session.py): the arena
// floor with a grid, boxes standing or floating (pillars, walls, blocks, rings; tunnel walls as
// see-through prisms) with height ticks, the autopilot's path as a glowing ribbon in the air, the
// goal ring over its pad, and the drone (body, four arms, spinning rotor discs, a soft shadow on
// the floor below). Cameras: chase, cockpit, bird's-eye (top-down) and free orbit. Pure, no DOM.

import { LAYER, boxFootprint, circleFootprint, elevatedBox, groundPoly, sortItems } from "./drawlist.js";
import { horizonY, makeCamera, orbitCamera, project, projectPolygon, projectSegment, scaleAt, toCamera } from "./projection.js";
import { followStep } from "./camera.js";
import { outcomeOf } from "./keeptrying.js";
import { applyFog, lightFactor, shade } from "./look.js";
import { renderView } from "./renderer.js";

export const DRONE_LOOK = {
  sky: "#060a12", skyGlow: "#2e3f5a", horizonGround: "#161d29",
  fog: { color: "#26354a", near: 6, far: 26, max: 0.65 },
  floor: "#1a2230", grid: "#2b3648", gridMajor: "#3d4b63", border: "#6a7a94",
  pillar: "#8a93a6", wall: "#a3875f", block: "#b0705a", ring: "#e0a83c", tunnel: "#6f8fb3", tick: "#e8edf5", edge: "#0b0f16",
  path: "#4fd1ff", goal: "#7dff9a", pad: "#24553a",
  body: "#e3e8f0", canopy: "#c7a6ff", arm: "#4a5263", front: "#ff8a4c", back: "#d6ddea", blade: "#f4f7fb", shadow: "#000000",
  trail: { success: "#4ade80", collision: "#ff5d5d", timeout: "#9aa4b5" },
};

export const TRAIL_COUNT = 40; // finished attempts kept
export const TRAIL_POINTS = 60; // most points of one trail
const TRAIL_CHUNK = 10; // segments per drawn line, so 40 trails stay far inside the item cap

export const DRONE_ITEM_CAP = 1200;
export const TUNNEL_ALPHA = 0.3;
export const TICK_STEP = 0.5; // m between height ticks; every second one is bold
export const TICK_RANGE = 10; // m: boxes farther away get no ticks
export const ARM = 0.12; // m, centre to rotor (synthax.drone.world.ARM)
export const ROTOR = 0.05; // m, rotor disc radius
export const SPIN = 40; // rad/s of the drawn blades

export const DRONE_CHASE = { back: 2.2, up: 0.55, pitch: 0.3, fov: 1.05 };
export const DRONE_COCKPIT = { forward: 0.16, up: 0.02, pitch: 0.12, fov: 1.25 };
export const DRONE_TOP = { up: 8, fov: 1.0 };
export const DRONE_FREE_DIST = 4; // m, the free orbit's first distance
const FOLLOW_OMEGA = 12; // 1/s, the chase and bird cameras' stiffness
export const CAMERA_MARGIN = 0.1; // m kept between the chase or cockpit camera and a box
export const CAMERA_FLOOR = 0.03; // m: the lowest the chase or cockpit camera goes (the drone rests at 0.04)

const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const scale = (a, k) => [a[0] * k, a[1] * k, a[2] * k];

// Body to world rotation of (roll, pitch, yaw): Rz(yaw) Ry(pitch) Rx(roll), as PyBullet's Euler angles.
export function rotation([roll, pitch, yaw]) {
  const cr = Math.cos(roll), sr = Math.sin(roll), cp = Math.cos(pitch), sp = Math.sin(pitch), cy = Math.cos(yaw), sy = Math.sin(yaw);
  return [
    [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
    [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
    [-sp, cp * sr, cp * cr],
  ];
}

export function rotate(R, v) {
  return [R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2], R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2], R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2]];
}

// A box of the drone in its body frame (centre c, half axes u, v, w): the faces facing the camera,
// lit, each ordered by its own depth so the model's parts paint far to near.
function bodyBox(cam, pos, R, c, axes, color, depth, edge) {
  const items = [];
  const world = (p) => add(pos, rotate(R, p));
  for (let k = 0; k < 3; k++) {
    const axis = axes[k], o1 = axes[(k + 1) % 3], o2 = axes[(k + 2) % 3];
    for (const s of [1, -1]) {
      const n = rotate(R, scale(axis, s)), fc = world(add(c, scale(axis, s)));
      if (n[0] * (cam.x - fc[0]) + n[1] * (cam.y - fc[1]) + n[2] * (cam.z - fc[2]) <= 0) continue;
      const corners = [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([a, b]) => world(add(add(add(c, scale(axis, s)), scale(o1, a)), scale(o2, b))));
      const p = projectPolygon(cam, corners);
      if (p) items.push({ kind: "poly", layer: LAYER.SOLID, depth, order: -p.depth, pts: p.pts, fill: shade(color, lightFactor(...n)), edge });
    }
  }
  return items;
}

// The drone model at its pose; `t` (s) turns the blades. Rotors on the nose side are `front`-coloured.
export function droneItems(cam, drone, look, t = 0, sides = 10) {
  const pos = drone.position, R = rotation(drone.attitude);
  const depth = toCamera(cam, pos)[2];
  const items = [];
  const z = Math.max(0, pos[2]), fade = Math.max(0.25, 1 - z / 4);
  for (const [r, alpha] of [[0.22 + 0.06 * z, 0.16 * fade], [0.13 + 0.03 * z, 0.3 * fade]]) {
    items.push(groundPoly(cam, circleFootprint(pos[0], pos[1], r, 16), { fill: look.shadow, alpha }, LAYER.MARKING, 0.002));
  }
  items.push(...bodyBox(cam, pos, R, [0, 0, 0], [[0.055, 0, 0], [0, 0.04, 0], [0, 0, 0.022]], look.body, depth, look.edge));
  items.push(...bodyBox(cam, pos, R, [0.01, 0, 0.03], [[0.03, 0, 0], [0, 0.022, 0], [0, 0, 0.008]], look.canopy, depth, look.edge));
  for (let i = 0; i < 4; i++) {
    const a = Math.PI / 4 + (i * Math.PI) / 2, d = [Math.cos(a), Math.sin(a), 0], across = [-Math.sin(a), Math.cos(a), 0];
    const hub = scale(d, ARM);
    items.push(...bodyBox(cam, pos, R, scale(d, ARM / 2), [scale(d, ARM / 2), scale(across, 0.009), [0, 0, 0.006]], look.arm, depth));
    items.push(...bodyBox(cam, pos, R, add(hub, [0, 0, 0.01]), [[0.013, 0, 0], [0, 0.013, 0], [0, 0, 0.012]], look.arm, depth));
    const top = add(hub, [0, 0, 0.026]), centre = add(pos, rotate(R, top));
    const ring = Array.from({ length: sides }, (_, k) => {
      const th = (2 * Math.PI * k) / sides;
      return add(pos, rotate(R, add(top, [ROTOR * Math.cos(th), ROTOR * Math.sin(th), 0])));
    });
    const disc = projectPolygon(cam, ring), own = toCamera(cam, centre)[2];
    if (disc) items.push({ kind: "poly", layer: LAYER.SOLID, depth, order: -own + 1e-3, pts: disc.pts, fill: d[0] > 0 ? look.front : look.back, alpha: 0.35 });
    const phi = SPIN * t * (i % 2 ? 1 : -1) + i, tip = [ROTOR * 0.95 * Math.cos(phi), ROTOR * 0.95 * Math.sin(phi), 0];
    const blade = projectSegment(cam, add(pos, rotate(R, add(top, tip))), add(pos, rotate(R, add(top, scale(tip, -1)))));
    if (blade) {
      const width = Math.min(6, Math.max(1, 0.01 * scaleAt(cam, own)));
      items.push({ kind: "line", layer: LAYER.SOLID, depth, order: -own + 2e-3, pts: blade.pts, stroke: look.blade, width, alpha: 0.9 });
    }
  }
  return items.filter(Boolean);
}

// Height ticks on the sides of a box that face the camera: a line every TICK_STEP m.
function tickItems(cam, fp, z0, z1, look, depth) {
  const items = [];
  for (let z = Math.ceil((z0 + 1e-6) / TICK_STEP) * TICK_STEP; z < z1 - 1e-6; z += TICK_STEP) {
    for (let i = 0; i < fp.length; i++) {
      const a = fp[i], b = fp[(i + 1) % fp.length], ex = b[0] - a[0], ey = b[1] - a[1];
      if (ey * (cam.x - a[0]) - ex * (cam.y - a[1]) <= 0) continue;
      const len = Math.hypot(ex, ey), ox = (ey / len) * 0.004, oy = (-ex / len) * 0.004; // just off the face
      const seg = projectSegment(cam, [a[0] + ox, a[1] + oy, z], [b[0] + ox, b[1] + oy, z]);
      const bold = Math.abs(z / (2 * TICK_STEP) - Math.round(z / (2 * TICK_STEP))) < 1e-6;
      if (seg) items.push({ kind: "line", layer: LAYER.SOLID, depth, order: 0.6, pts: seg.pts, stroke: look.tick, width: bold ? 2 : 1, alpha: bold ? 0.7 : 0.4 });
    }
  }
  return items;
}

// One scene box: an elevated prism coloured by kind (tunnel walls see-through, without ticks).
export function boxItems(cam, box, look) {
  const fp = boxFootprint(box.center[0], box.center[1], box.half[0], box.half[1]);
  const depth = toCamera(cam, [box.center[0], box.center[1], (box.z0 + box.z1) / 2])[2];
  const tunnel = box.kind === "tunnel";
  const style = tunnel ? { color: look.tunnel, alpha: TUNNEL_ALPHA } : { color: look[box.kind] || look.pillar, edge: look.edge };
  const items = elevatedBox(cam, fp, box.z0, box.z1, style, 0, depth);
  if (!tunnel && Math.hypot(box.center[0] - cam.x, box.center[1] - cam.y) < TICK_RANGE) items.push(...tickItems(cam, fp, box.z0, box.z1, look, depth));
  return items;
}

function lineItem(cam, a, b, stroke, width, layer = LAYER.MARKING, extra = {}) {
  const seg = projectSegment(cam, a, b);
  return seg && { kind: "line", layer, depth: seg.depth, order: 0, pts: seg.pts, stroke, width, ...extra };
}

// The arena floor, a 1 m grid (every 5 m bolder) and its border.
export function floorItems(cam, arena, look) {
  const [sx, sy] = arena;
  const items = [groundPoly(cam, [[0, 0], [sx, 0], [sx, sy], [0, sy]], { fill: look.floor })];
  for (let x = 1; x < sx - 1e-6; x += 1) items.push(lineItem(cam, [x, 0, 0], [x, sy, 0], x % 5 ? look.grid : look.gridMajor, 1));
  for (let y = 1; y < sy - 1e-6; y += 1) items.push(lineItem(cam, [0, y, 0], [sx, y, 0], y % 5 ? look.grid : look.gridMajor, 1));
  const c = [[0, 0, 0], [sx, 0, 0], [sx, sy, 0], [0, sy, 0]];
  for (let i = 0; i < 4; i++) items.push(lineItem(cam, c[i], c[(i + 1) % 4], look.border, 2));
  return items.filter(Boolean);
}

// The planned path as a glowing ribbon in the air: one line per segment, thinner with distance.
export function pathItems(cam, path, look) {
  const items = [];
  for (let i = 0; i + 1 < path.length; i++) {
    const seg = projectSegment(cam, path[i], path[i + 1]);
    if (!seg) continue;
    const width = Math.min(14, Math.max(1.5, 0.035 * scaleAt(cam, seg.depth)));
    items.push({ kind: "line", layer: LAYER.SOLID, depth: seg.depth, order: 0, pts: seg.pts, stroke: look.path, width, alpha: 0.8, glow: look.path });
  }
  return items;
}

// The goal: a glowing ring at its height, a pad on the floor below and a dashed stem between.
export function goalItems(cam, goal, look, segments = 24) {
  const [gx, gy, gz] = goal.position, r = goal.radius;
  const items = [groundPoly(cam, circleFootprint(gx, gy, r, segments), { fill: look.pad }, LAYER.MARKING, 0.003)];
  items.push(lineItem(cam, [gx, gy, 0], [gx, gy, gz], look.goal, 1.5, LAYER.SOLID, { dash: [6, 6], alpha: 0.6 }));
  const ring = circleFootprint(gx, gy, r, segments);
  for (let i = 0; i < segments; i++) {
    const a = ring[i], b = ring[(i + 1) % segments];
    const seg = projectSegment(cam, [a[0], a[1], gz], [b[0], b[1], gz]);
    if (seg) {
      const width = Math.min(10, Math.max(1.5, 0.03 * scaleAt(cam, seg.depth)));
      items.push({ kind: "line", layer: LAYER.SOLID, depth: seg.depth, order: 0, pts: seg.pts, stroke: look.goal, width, glow: look.goal });
    }
  }
  return items.filter(Boolean);
}

export const newTrails = (key = "") => ({ key, seed: null, step: 0, points: [], filed: false, list: [] });

const thin = (points) => points.length <= TRAIL_POINTS ? points
  : Array.from({ length: TRAIL_POINTS }, (_, i) => points[Math.round((i * (points.length - 1)) / (TRAIL_POINTS - 1))]);

// One frame into the trails: the attempt being flown is collected and, when it ends, filed with how
// it ended. Another pilot, scene or phase is another world, so its trails start empty.
export function trailStep(trails, frame) {
  const key = `${frame.driver} ${frame.scene} ${frame.stage}`;
  const t = key === trails.key ? trails : newTrails(key);
  if (frame.waiting) return t;
  const fresh = frame.seed !== t.seed || frame.step < t.step;
  if (!fresh && (t.filed || frame.step === t.step)) return t;
  const points = [...(fresh ? [] : t.points), frame.drone.position];
  const outcome = outcomeOf(frame);
  const list = outcome && points.length > 1 ? [...t.list, { points: thin(points), outcome }].slice(-TRAIL_COUNT) : t.list;
  return { key, seed: frame.seed, step: frame.step, points, filed: Boolean(outcome), list };
}

// The finished attempts' flights, older ones fainter (all alike with reduced motion), and a cross
// where one crashed.
export function trailItems(cam, list, look, reduced = false) {
  const items = [];
  list.forEach(({ points, outcome }, i) => {
    const age = list.length - 1 - i;
    const style = { stroke: look.trail[outcome], width: 2, alpha: reduced ? 0.6 : 0.8 - (0.65 * age) / (TRAIL_COUNT - 1) };
    let line = null;
    const flush = () => {
      if (line) items.push({ kind: "line", layer: LAYER.SOLID, depth: line.depth / line.count, order: 0, pts: line.pts, ...style });
      line = null;
    };
    for (let k = 0; k + 1 < points.length; k++) {
      const seg = projectSegment(cam, points[k], points[k + 1]);
      const joins = seg && line && line.count < TRAIL_CHUNK && seg.pts[0].join() === line.pts.at(-1).join();
      if (!joins) flush();
      if (!seg) continue;
      line ??= { pts: [seg.pts[0]], depth: 0, count: 0 };
      line.pts.push(seg.pts[1]);
      line.depth += seg.depth;
      line.count += 1;
    }
    flush();
    const at = outcome === "collision" && project(cam, points.at(-1));
    if (!at) return;
    const [x, y, depth] = at, r = Math.min(12, Math.max(4, 0.08 * scaleAt(cam, depth)));
    for (const s of [1, -1]) items.push({ kind: "line", layer: LAYER.SOLID, depth, order: 0.1, pts: [[x - r, y - s * r], [x + r, y + s * r]], ...style, width: 3 });
  });
  return items;
}

// Keep the `cap` nearest items, in their order.
export function capItems(items, cap = DRONE_ITEM_CAP) {
  if (items.length <= cap) return items;
  const keep = new Set(items.map((it, i) => [it.depth, i]).sort((a, b) => a[0] - b[0]).slice(0, cap).map(([, i]) => i));
  return items.filter((_, i) => keep.has(i));
}

// The whole picture of a frame through a camera, fogged, sorted and capped.
export function buildDroneItems(cam, frame, look, tier, t = 0, trails = [], reduced = false) {
  const items = [
    ...floorItems(cam, frame.arena, look),
    ...frame.boxes.flatMap((b) => boxItems(cam, b, look)),
    ...pathItems(cam, frame.path, look),
    ...trailItems(cam, trails, look, reduced),
    ...goalItems(cam, frame.goal, look),
    ...droneItems(cam, frame.drone, look, t, tier.sides),
  ];
  if (look.fog) applyFog(items, look.fog, [LAYER.MARKING, LAYER.SOLID]);
  return capItems(sortItems(items));
}

// First t in [0, 1] at which the segment p + t d is inside the box [lo, hi] (slab test), or null.
function entryT(p, d, lo, hi) {
  let t0 = 0, t1 = 1;
  for (let i = 0; i < 3; i++) {
    if (Math.abs(d[i]) < 1e-12) {
      if (p[i] < lo[i] || p[i] > hi[i]) return null;
      continue;
    }
    const a = (lo[i] - p[i]) / d[i], b = (hi[i] - p[i]) / d[i];
    t0 = Math.max(t0, Math.min(a, b));
    t1 = Math.min(t1, Math.max(a, b));
    if (t0 > t1) return null;
  }
  return t0;
}

// The camera position `eye` pulled along the line toward `target` (the drone) until it is outside
// every box (kept `margin` away, or less when the drone is already closer than that) and above the
// floor. Pure. A box the drone is inside is ignored: nothing can be done about that one.
export function pullOutOfBoxes(eye, target, boxes, margin = CAMERA_MARGIN, floor = CAMERA_FLOOR) {
  const d = [eye[0] - target[0], eye[1] - target[1], eye[2] - target[2]];
  let t = 1;
  if (eye[2] < floor) t = target[2] > floor ? (floor - target[2]) / d[2] : 0;
  for (const b of boxes) {
    for (const m of [margin, 0]) {
      const lo = [b.center[0] - b.half[0] - m, b.center[1] - b.half[1] - m, b.z0 - m];
      const hi = [b.center[0] + b.half[0] + m, b.center[1] + b.half[1] + m, b.z1 + m];
      if (target.every((v, i) => v >= lo[i] && v <= hi[i])) continue; // the drone is inside: try the plain box
      const at = entryT(target, d, lo, hi);
      if (at !== null) t = Math.min(t, Math.max(0, at - 1e-6));
      break;
    }
  }
  return [target[0] + t * d[0], target[1] + t * d[1], Math.max(floor, target[2] + t * d[2])];
}

// The smoothed follow of a drone, `dt` s of flight later. No look-ahead: unlike a car, a drone need not
// fly where its nose points. Stiffer than the car's, so a fast flight stays in view.
export function droneFollow(follow, drone, dt) {
  const [x, y] = drone.position;
  return followStep(follow, { pose: [x, y, drone.attitude[2]], speed: 0, yaw_rate: 0 }, dt, FOLLOW_OMEGA);
}

// The camera of a mode (viewmode.CAMERAS) for a drone: `follow` is droneFollow's state of
// the drone's ground position and heading; `free` is { tx, ty, tz, dist, yaw, pitch }. The chase and
// cockpit cameras are kept out of `boxes` (the frame's boxes).
export function droneCamera(kind, drone, follow, free, width, height, boxes = []) {
  const [x, y, z] = drone.position, yaw = drone.attitude[2];
  if (kind === "cockpit") {
    const c = DRONE_COCKPIT;
    const [ex, ey, ez] = pullOutOfBoxes([x + c.forward * Math.cos(yaw), y + c.forward * Math.sin(yaw), z + c.up], drone.position, boxes);
    return makeCamera({ x: ex, y: ey, z: ez, yaw, pitch: c.pitch, fov: c.fov, near: 0.02, width, height });
  }
  if (kind === "bird") return makeCamera({ x: follow.x, y: follow.y, z: z + DRONE_TOP.up, yaw: follow.yaw, pitch: Math.PI / 2, fov: DRONE_TOP.fov, width, height });
  if (kind === "free" && free) return orbitCamera([free.tx, free.ty, free.tz], free.dist, free.yaw, free.pitch, { fov: 1.0, width, height });
  const c = DRONE_CHASE;
  const [ex, ey, ez] = pullOutOfBoxes([follow.x - c.back * Math.cos(follow.yaw), follow.y - c.back * Math.sin(follow.yaw), z + c.up], drone.position, boxes);
  return makeCamera({ x: ex, y: ey, z: ez, yaw: follow.yaw, pitch: c.pitch, fov: c.fov, width, height });
}

// Paint one viewport ({ x, y, width, height }) of a frame through a camera.
export function drawDroneView(ctx, vp, cam, frame, look, tier, t = 0, trails = [], reduced = false) {
  const items = buildDroneItems(cam, frame, look, tier, t, trails, reduced);
  renderView(ctx, { ...vp, horizon: horizonY(cam), sky: look.sky, glow: look.skyGlow, ground: look.horizonGround }, items, tier);
  return items.length;
}
