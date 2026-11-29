// Draw lists for the demo view: screen-space polygons, lines and text with a depth, built
// from world geometry through a camera (projection.js). Pure functions, no DOM.
//
// An item is { kind: "poly" | "line" | "text", layer, depth, order, ... }:
//   poly: pts [[x, y], ...], fill, stroke?, alpha?, glow?, shadow?
//   line: pts [[x, y], [x, y]], stroke, width (px), dash? ([px, px]), alpha?, glow?
//   text: x, y, text, color, size (px), align?, background?
// sortItems orders them for the painter's algorithm: by layer, then far to near, then by
// `order` (the faces of one solid share its depth and keep their build order).

import { projectPolygon, project, toCamera } from "./projection.js";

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

// An extruded footprint from z0 to z1: the sides facing the camera, then the top (when the
// camera is above it). Every face gets the solid's depth (its centre's), so solids sort
// against each other as wholes and their faces keep this order. `style` has top, side
// (fill colours) and optional stroke, alpha. Parts of one model pass the model's `depth`.
export function prism(cam, footprint, z0, z1, style, order = 0, depth = undefined) {
  const [cx, cy] = centroid(footprint);
  depth ??= toCamera(cam, [cx, cy, (z0 + z1) / 2])[2];
  const items = [];
  const n = footprint.length;
  for (let i = 0; i < n; i++) {
    const a = footprint[i], b = footprint[(i + 1) % n];
    const nx = b[1] - a[1], ny = a[0] - b[0]; // outward normal of a CCW edge
    if (nx * (cam.x - a[0]) + ny * (cam.y - a[1]) <= 0) continue;
    const p = projectPolygon(cam, [[a[0], a[1], z0], [b[0], b[1], z0], [b[0], b[1], z1], [a[0], a[1], z1]]);
    if (p) items.push({ kind: "poly", layer: LAYER.SOLID, depth, order: order + items.length * 1e-3, pts: p.pts, fill: style.side, stroke: style.stroke, alpha: style.alpha });
  }
  if (cam.z > z1) {
    const p = projectPolygon(cam, footprint.map(([x, y]) => [x, y, z1]));
    if (p) items.push({ kind: "poly", layer: LAYER.SOLID, depth, order: order + 0.5, pts: p.pts, fill: style.top, stroke: style.stroke, alpha: style.alpha });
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

// The static scene: ground, roads under the lane paths, dashed lane edges and the obstacles
// within `range` metres as low prisms. `colors`: ground, road, laneLine, obstacleTop,
// obstacleSide, wallTop, wallSide.
export function sceneItems(cam, scene, colors, opts = {}) {
  const range = opts.range ?? 12;
  const items = [];
  const b = scene.bounds;
  items.push(groundPoly(cam, [[b.min[0], b.min[1]], [b.max[0], b.min[1]], [b.max[0], b.max[1]], [b.min[0], b.max[1]]], { fill: colors.ground }));
  const lanes = scene.paths.filter((p) => p.kind === "lane");
  for (const lane of lanes) for (const q of strip(lane.points, lane.width)) items.push(groundPoly(cam, q, { fill: colors.road }, LAYER.ROAD));
  const zone = scene.overlays && scene.overlays.zone;
  if (zone) {
    const [[x0, y0], [x1, y1]] = zone;
    items.push(groundPoly(cam, [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], { fill: colors.road }, LAYER.ROAD));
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
    const wall = o.tag === "boundary";
    const style = { top: wall ? colors.wallTop : colors.obstacleTop, side: wall ? colors.wallSide : colors.obstacleSide };
    const h = Math.min(o.height ?? OBSTACLE_HEIGHT, OBSTACLE_HEIGHT);
    items.push(...prism(cam, boxFootprint(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1], o.yaw || 0), 0, h, style));
  }
  return items.filter(Boolean);
}
