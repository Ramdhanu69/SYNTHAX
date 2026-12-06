// Draw lists for the demo view: screen-space polygons, lines and text with a depth, built
// from world geometry through a camera (projection.js). Pure functions, no DOM.
//
// An item is { kind: "poly" | "line" | "text", layer, depth, order, ... }:
//   poly: pts [[x, y], ...], fill, stroke?, edge? (outline on the high tier), texture?, alpha?, glow?, shadow?
//   polys: polys [pts, ...] (one fill for many small polygons, such as window rows), fill
//   line: pts [[x, y], [x, y]], stroke, width (px), dash? ([px, px]), alpha?, glow?
//   text: x, y, text, color, size (px), align?, background?
//   band: y, height, width, color, clear (a vertical gradient: the fog over the far ground)
// sortItems orders them for the painter's algorithm: by layer, then far to near, then by
// `order` (the faces of one solid share its depth and keep their build order).

import { projectPolygon, project, toCamera } from "./projection.js";
import { lightFactor, shade } from "./look.js";

export const LAYER = { GROUND: 0, ROAD: 1, MARKING: 2, OVERLAY: 3, SOLID: 4, LABEL: 5 };
export const OBSTACLE_HEIGHT = 0.3; // m: obstacles are drawn as low prisms

export function sortItems(items) {
  return items
    .map((item, i) => [item, i])
    .sort(([a, i], [b, j]) => a.layer - b.layer || b.depth - a.depth || (a.order || 0) - (b.order || 0) || i - j)
    .map(([item]) => item);
}

export function groundPoly(cam, world, style, layer = LAYER.GROUND, z = 0) {
  const p = projectPolygon(cam, world.map(([x, y]) => [x, y, z]));
  return p && { kind: "poly", layer, depth: p.depth, order: 0, pts: p.pts, ...style };
}

// A painted ground line `widthM` metres wide: a ground quad, so it narrows with distance.
export function groundLine(cam, a, b, widthM, style, layer = LAYER.MARKING, z = 0) {
  return groundPoly(cam, strip([a, b], widthM)[0], style, layer, z);
}

// The painted pieces of a dashed line from a to b: [[start, end], ...], `on` m painted then
// `off` m bare, starting painted at a.
export function dashes(a, b, on, off) {
  const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const at = (s) => [a[0] + ((b[0] - a[0]) * s) / len, a[1] + ((b[1] - a[1]) * s) / len];
  const out = [];
  for (let s = 0; s < len; s += on + off) out.push([at(s), at(Math.min(len, s + on))]);
  return out;
}

export function text(cam, p, str, style, layer = LAYER.LABEL) {
  const s = project(cam, p);
  return s && { kind: "text", layer, depth: s[2], order: 0, x: s[0], y: s[1], text: str, size: 12, ...style };
}

// Footprints are counter-clockwise seen from above.
export function boxFootprint(cx, cy, hx, hy, yaw = 0) {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  return [[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]].map(([x, y]) => [cx + c * x - s * y, cy + s * x + c * y]);
}

export function circleFootprint(cx, cy, r, n = 8) {
  return Array.from({ length: n }, (_, i) => [cx + r * Math.cos((2 * Math.PI * i) / n), cy + r * Math.sin((2 * Math.PI * i) / n)]);
}

function centroid(points) {
  const n = points.length;
  return [points.reduce((s, p) => s + p[0], 0) / n, points.reduce((s, p) => s + p[1], 0) / n];
}

// An extruded footprint from z0 to z1 (or a tapered one, to the `top` footprint): the sides
// facing the camera, then the top (when the camera is above it). Every face gets the
// solid's depth (its centre's), so solids sort against each other as wholes and their faces
// keep this order. `style`: either `color` (lit per face from the sun, look.js) or `top` and
// `side`; optional `edge` (thin outline), stroke, alpha. Parts of one model pass its `depth`.
export function prism(cam, footprint, z0, z1, style, order = 0, depth = undefined, top = footprint) {
  const [cx, cy] = centroid(footprint);
  depth ??= toCamera(cam, [cx, cy, (z0 + z1) / 2])[2];
  const items = [];
  const n = footprint.length, h = z1 - z0;
  const face = (pts, fill, o) => ({ kind: "poly", layer: LAYER.SOLID, depth, order: o, pts, fill, stroke: style.stroke, edge: style.edge, alpha: style.alpha });
  for (let i = 0; i < n; i++) {
    const a = footprint[i], b = footprint[(i + 1) % n], at = top[i], bt = top[(i + 1) % n];
    // Outward normal (b - a) x (at - a); for a straight side it is the CCW edge's normal.
    const ex = b[0] - a[0], ey = b[1] - a[1], ux = at[0] - a[0], uy = at[1] - a[1];
    const nx = ey * h, ny = -ex * h, nz = ex * uy - ey * ux;
    if (nx * (cam.x - a[0]) + ny * (cam.y - a[1]) + nz * (cam.z - z0) <= 0) continue;
    const p = projectPolygon(cam, [[a[0], a[1], z0], [b[0], b[1], z0], [bt[0], bt[1], z1], [at[0], at[1], z1]]);
    if (p) items.push(face(p.pts, style.color ? shade(style.color, lightFactor(nx, ny, nz)) : style.side, order + items.length * 1e-3));
  }
  if (cam.z > z1) {
    const p = projectPolygon(cam, top.map(([x, y]) => [x, y, z1]));
    if (p) items.push(face(p.pts, style.color || style.top, order + 0.5));
  }
  return items;
}

// A box that may float above the ground (a roof block, the top bar of a ring): the prism from z0
// to z1, and its underside when the camera is below it.
export function elevatedBox(cam, footprint, z0, z1, style, order = 0, depth = undefined) {
  const [cx, cy] = centroid(footprint);
  depth ??= toCamera(cam, [cx, cy, (z0 + z1) / 2])[2];
  const items = prism(cam, footprint, z0, z1, style, order, depth);
  if (cam.z < z0) {
    const p = projectPolygon(cam, footprint.map(([x, y]) => [x, y, z0]));
    const fill = style.color ? shade(style.color, lightFactor(0, 0, -1)) : style.side;
    if (p) items.push({ kind: "poly", layer: LAYER.SOLID, depth, order: order + 0.5, pts: p.pts, fill, stroke: style.stroke, edge: style.edge, alpha: style.alpha });
  }
  return items;
}

// A polyline `width` metres wide as one ground quad per segment.
export function strip(points, width) {
  const quads = [];
  for (let i = 0; i + 1 < points.length; i++) {
    const [ax, ay] = points[i], [bx, by] = points[i + 1];
    const len = Math.hypot(bx - ax, by - ay) || 1;
    const ox = (-(by - ay) / len) * (width / 2), oy = ((bx - ax) / len) * (width / 2);
    quads.push([[ax - ox, ay - oy], [bx - ox, by - oy], [bx + ox, by + oy], [ax + ox, ay + oy]]);
  }
  return quads;
}

function offset(points, d) {
  return strip(points, 2 * d).map((q) => [q[3], q[2]]);
}

function near(cam, x, y, range) {
  return Math.hypot(x - cam.x, y - cam.y) <= range;
}

function distanceToPolyline(p, points) {
  let best = Infinity;
  for (let i = 0; i + 1 < points.length; i++) {
    const [ax, ay] = points[i], [bx, by] = points[i + 1];
    const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy || 1;
    const t = Math.min(1, Math.max(0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / len2));
    best = Math.min(best, Math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy));
  }
  return best;
}

export const KERB = { width: 0.035, height: 0.015 }; // m

// Kerb centrelines: the lane edges no other lane continues, moved out by half a kerb.
export function kerbLines(lanes) {
  const out = [];
  for (const lane of lanes) {
    for (const side of [-1, 1]) {
      const edges = offset(lane.points, (side * lane.width) / 2), kerbs = offset(lane.points, side * (lane.width / 2 + KERB.width / 2));
      edges.forEach(([a, b], i) => {
        const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        if (!lanes.some((o) => o !== lane && distanceToPolyline(mid, o.points) <= o.width / 2 + 1e-6)) out.push(kerbs[i]);
      });
    }
  }
  return out;
}

export const BUILDING = { gap: 0.14, minHeight: 0.26, maxHeight: 0.5, split: 1.2 }; // m
export const WINDOW = { width: 0.09, height: 0.045, column: 0.2, row: 0.1, first: 0.07, top: 0.04, range: 8, lit: 0.6 }; // m; lit share

// A fixed pseudo-random number in [0, 1) for a window, so the same windows are always lit.
function windowLit(x, y, side, row, col) {
  const v = Math.sin(x * 12.9898 + y * 78.233 + side * 3.71 + row * 11.31 + col * 5.93) * 43758.5453;
  return v - Math.floor(v) < WINDOW.lit;
}

function hash(text) {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return (h >>> 0) / 4294967296;
}

// A building block split into a 2 x 2 group (when it is large) of low buildings with set
// heights: [{ footprint, height, shade }], the same for the same obstacle id.
export function buildingParts(o) {
  const [hx, hy] = o.half_extents, yaw = o.yaw || 0, c = Math.cos(yaw), s = Math.sin(yaw);
  const nx = hx > BUILDING.split ? 2 : 1, ny = hy > BUILDING.split ? 2 : 1;
  const px = hx / nx - (nx > 1 ? BUILDING.gap / 2 : 0), py = hy / ny - (ny > 1 ? BUILDING.gap / 2 : 0);
  const parts = [];
  for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
    const lx = -hx + (2 * i + 1) * (hx / nx), ly = -hy + (2 * j + 1) * (hy / ny), r = hash(`${o.id}:${i}:${j}`);
    parts.push({
      footprint: boxFootprint(o.center[0] + c * lx - s * ly, o.center[1] + s * lx + c * ly, px, py, yaw),
      height: BUILDING.minHeight + r * (BUILDING.maxHeight - BUILDING.minHeight), shade: Math.floor(r * 997) % 3,
    });
  }
  return parts;
}

// Window rows on the sides of a building that face the camera (a fixed share of them lit):
// one multi-polygon per side, drawn just after the building's faces.
export function windowItems(cam, footprint, height, fill, depth, order = 0) {
  const items = [], n = footprint.length;
  for (let i = 0; i < n; i++) {
    const a = footprint[i], b = footprint[(i + 1) % n];
    const ex = b[0] - a[0], ey = b[1] - a[1], len = Math.hypot(ex, ey);
    if (ey * (cam.x - a[0]) - ex * (cam.y - a[1]) <= 0) continue;
    if (!near(cam, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, WINDOW.range)) continue;
    const ux = ex / len, uy = ey / len, ox = (uy * 0.003), oy = (-ux * 0.003); // just off the wall
    const cols = Math.floor((len - WINDOW.column / 2) / WINDOW.column);
    const margin = (len - cols * WINDOW.column) / 2 + (WINDOW.column - WINDOW.width) / 2;
    const polys = [];
    for (let z = WINDOW.first, row = 0; z + WINDOW.height <= height - WINDOW.top; z += WINDOW.row, row++) {
      for (let k = 0; k < cols; k++) {
        if (!windowLit(a[0], a[1], i, row, k)) continue;
        const s0 = margin + k * WINDOW.column, s1 = s0 + WINDOW.width;
        const p0 = [a[0] + ux * s0 + ox, a[1] + uy * s0 + oy], p1 = [a[0] + ux * s1 + ox, a[1] + uy * s1 + oy];
        const p = projectPolygon(cam, [[p0[0], p0[1], z], [p1[0], p1[1], z], [p1[0], p1[1], z + WINDOW.height], [p0[0], p0[1], z + WINDOW.height]]);
        if (p) polys.push(p.pts);
      }
    }
    if (polys.length) items.push({ kind: "polys", layer: LAYER.SOLID, depth, order: order + 0.4 + i * 1e-3, polys, fill });
  }
  return items;
}

// The static scene: ground, roads under the lane paths, dashed lane edges and the obstacles
// within `range` metres as low prisms. `colors`: ground, road, laneLine, obstacleTop,
// obstacleSide, wallTop, wallSide; optional (the full look): kerb (kerbs along road edges),
// buildings (colours) and window (building blocks become lit buildings with window rows),
// lit (obstacles lit from the sun) and edge (outlines). `opts.detail` adds the window rows.
export function sceneItems(cam, scene, colors, opts = {}) {
  const range = opts.range ?? 12;
  const items = [];
  const b = scene.bounds;
  items.push(groundPoly(cam, [[b.min[0], b.min[1]], [b.max[0], b.min[1]], [b.max[0], b.max[1]], [b.min[0], b.max[1]]], { fill: colors.ground }));
  const lanes = scene.paths.filter((p) => p.kind === "lane");
  for (const lane of lanes) for (const q of strip(lane.points, lane.width)) items.push(groundPoly(cam, q, { fill: colors.road, texture: "asphalt" }, LAYER.ROAD));
  const zone = scene.overlays && scene.overlays.zone;
  if (zone) {
    const [[x0, y0], [x1, y1]] = zone;
    items.push(groundPoly(cam, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], { fill: colors.road, texture: "asphalt" }, LAYER.ROAD));
  }
  if (colors.kerb) {
    for (const k of kerbLines(lanes)) items.push(...prism(cam, strip(k, KERB.width)[0], 0, KERB.height, { color: colors.kerb, edge: colors.edge }));
  }
  for (const lane of lanes) {
    for (const side of [-1, 1]) {
      for (const [a, b2] of offset(lane.points, (side * lane.width) / 2)) {
        for (const [p, q] of dashes(a, b2, 0.12, 0.12)) items.push(groundLine(cam, p, q, 0.015, { fill: colors.laneLine, lane: true }));
      }
    }
  }
  for (const o of scene.obstacles) {
    if (o.shape !== "box" || !near(cam, o.center[0], o.center[1], range + Math.hypot(...o.half_extents))) continue;
    if (o.tag === "building" && colors.buildings) {
      for (const b of buildingParts(o)) {
        const [cx, cy] = centroid(b.footprint), depth = toCamera(cam, [cx, cy, b.height / 2])[2];
        items.push(...prism(cam, b.footprint, 0, b.height, { color: colors.buildings[b.shade], edge: colors.edge }, 0, depth));
        if (opts.detail) items.push(...windowItems(cam, b.footprint, b.height, colors.window, depth));
      }
      continue;
    }
    if (colors.lit) {
      const h = Math.min(o.height ?? OBSTACLE_HEIGHT, OBSTACLE_HEIGHT);
      const color = o.tag === "boundary" ? colors.wallTop : colors.obstacleTop;
      items.push(...prism(cam, boxFootprint(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1], o.yaw || 0), 0, h, { color, edge: colors.edge }));
      continue;
    }
    const wall = o.tag === "boundary";
    const style = { top: wall ? colors.wallTop : colors.obstacleTop, side: wall ? colors.wallSide : colors.obstacleSide };
    const h = Math.min(o.height ?? OBSTACLE_HEIGHT, OBSTACLE_HEIGHT);
    items.push(...prism(cam, boxFootprint(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1], o.yaw || 0), 0, h, style));
  }
  return items.filter(Boolean);
}
