// Ground overlays of the demo view (scene.overlays from the server): the planned route
// ahead of the ego as a glowing ribbon that fades with distance, the stop line, and the
// conflict zone, highlighted while the ego is near it. Pure functions, no DOM.

import { LAYER, dashes, groundPoly, groundLine, strip } from "./drawlist.js";

export const RIBBON_WIDTH = 0.16; // m
export const STOP_LINE_WIDTH = 0.05; // m
export const ZONE_NEAR = 1.0; // m: the zone is highlighted when the ego is this close
export const STEP = 0.25; // m between ribbon pieces

// The part of a polyline after the point nearest (x, y), starting at that point.
export function routeAhead(route, x, y) {
  let best = { d: Infinity, i: 0, p: route[0] };
  for (let i = 0; i + 1 < route.length; i++) {
    const [ax, ay] = route[i], [bx, by] = route[i + 1];
    const dx = bx - ax, dy = by - ay, len2 = dx * dx + dy * dy;
    const t = len2 ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / len2)) : 0;
    const p = [ax + t * dx, ay + t * dy];
    const d = Math.hypot(x - p[0], y - p[1]);
    if (d < best.d) best = { d, i, p };
  }
  const rest = route.slice(best.i + 1);
  if (rest.length && rest[0][0] === best.p[0] && rest[0][1] === best.p[1]) rest.shift();
  return [best.p, ...rest];
}

// Points every `step` m along a polyline (and its last point).
export function resample(points, step = STEP) {
  const out = [points[0]];
  let carry = 0;
  for (let i = 0; i + 1 < points.length; i++) {
    const [ax, ay] = points[i], [bx, by] = points[i + 1];
    const len = Math.hypot(bx - ax, by - ay);
    let s = step - carry;
    for (; s < len; s += step) out.push([ax + ((bx - ax) * s) / len, ay + ((by - ay) * s) / len]);
    carry = len - (s - step);
  }
  const last = points[points.length - 1], end = out[out.length - 1];
  if (end[0] !== last[0] || end[1] !== last[1]) out.push(last);
  return out;
}

export function distanceToRect([[x0, y0], [x1, y1]], x, y) {
  return Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
}

// `theme`: route, stopLine, zone, zoneEdge colours.
export function overlayItems(cam, overlays, ego, theme, length = 6) {
  if (!overlays) return [];
  const items = [];
  const [x, y] = ego;
  const ahead = resample(routeAhead(overlays.route, x, y));
  const pieces = strip(ahead, RIBBON_WIDTH);
  pieces.forEach((quad, i) => {
    const along = i * STEP;
    if (along > length) return;
    const item = groundPoly(cam, quad, { fill: theme.route, alpha: 0.75 * (1 - along / length) + 0.1, glow: theme.route }, LAYER.OVERLAY, 0.002);
    if (item) items.push(item);
  });
  if (overlays.stop_line) {
    const [a, b] = overlays.stop_line;
    const line = groundLine(cam, a, b, STOP_LINE_WIDTH, { fill: theme.stopLine, stopLine: true }, LAYER.OVERLAY, 0.002);
    if (line) items.push(line);
  }
  if (overlays.zone) {
    const [[x0, y0], [x1, y1]] = overlays.zone;
    const active = distanceToRect(overlays.zone, x, y) <= ZONE_NEAR;
    const corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
    const fill = groundPoly(cam, corners, { fill: theme.zone, alpha: active ? 0.2 : 0.07, zone: true }, LAYER.MARKING, 0.001);
    if (fill) items.push(fill);
    for (let i = 0; i < 4; i++) {
      for (const [p, q] of dashes(corners[i], corners[(i + 1) % 4], 0.1, 0.08)) {
        const edge = groundLine(cam, p, q, 0.025, { fill: theme.zoneEdge, alpha: active ? 1 : 0.45, glow: active ? theme.zoneEdge : undefined, zoneEdge: true }, LAYER.MARKING, 0.001);
        if (edge) items.push(edge);
      }
    }
  }
  return items;
}
