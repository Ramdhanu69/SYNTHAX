// Brackets and labels around detected objects (frame.objects), coloured by risk. Pure
// functions, no DOM.

import { LAYER, OBSTACLE_HEIGHT, boxFootprint, circleFootprint } from "./drawlist.js";
import { PEDESTRIAN, POLE_HEIGHT } from "./figures.js";
import { project, toCamera } from "./projection.js";
import { RISK_SHAPES, botColor, riskGlyph } from "./theme.js";
import { BODY_HEIGHT, CABIN_HEIGHT } from "./vehicles.js";

export const MAX_LABELS = 6;

// Closing speed along the line of sight: negative when the object comes nearer.
export function radialSpeed(obj) {
  const [x, y] = obj.position, [vx, vy] = obj.velocity;
  const d = Math.hypot(x, y);
  return d < 1e-9 ? 0 : (x * vx + y * vy) / d;
}

export function formatSpeed(v) {
  const r = Math.round(v * 100) / 100;
  return (r > 0 ? "+" : r < 0 ? "−" : "") + Math.abs(r).toFixed(2) + " m/s";
}

// Extra bots are named with their driver: "extra1 (path) 2.4 m +0.10 m/s".
export function labelText(obj) {
  const name = obj.driver ? `${obj.id} (${obj.driver})` : obj.kind;
  return `${name} ${obj.distance.toFixed(1)} m ${formatSpeed(radialSpeed(obj))}`;
}

// The world footprint and height of what an object is, or null if it is not in view data.
export function objectShape(obj, frame, scene) {
  if (obj.kind === "obstacle") {
    const o = scene.obstacles.find((s) => s.id === obj.id);
    if (!o) return null;
    if (o.shape === "cylinder") return { footprint: circleFootprint(o.center[0], o.center[1], o.radius, 8), height: Math.min(o.height ?? POLE_HEIGHT, POLE_HEIGHT) };
    return { footprint: boxFootprint(o.center[0], o.center[1], o.half_extents[0], o.half_extents[1], o.yaw || 0), height: Math.min(o.height ?? OBSTACLE_HEIGHT, OBSTACLE_HEIGHT) };
  }
  const v = frame.vehicles.find((s) => s.id === obj.id);
  if (!v) return null;
  const [x, y, yaw] = v.pose;
  if (obj.kind === "pedestrian") return { footprint: circleFootprint(x, y, PEDESTRIAN.radius, 8), height: PEDESTRIAN.height + PEDESTRIAN.headHeight };
  return { footprint: boxFootprint(x, y, v.size[0], v.size[1], yaw), height: BODY_HEIGHT + CABIN_HEIGHT };
}

// The screen box [x0, y0, x1, y1] of a shape, or null when no corner is in front of the camera.
export function screenBox(cam, shape) {
  const pts = [];
  for (const [x, y] of shape.footprint) for (const z of [0, shape.height]) {
    const s = project(cam, [x, y, z]);
    if (s) pts.push(s);
  }
  if (!pts.length) return null;
  const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
}

// Corner brackets (8 lines) around a screen box, inflated by `pad` px, arms at most `arm` px.
export function bracketLines([x0, y0, x1, y1], pad = 3, arm = 18) {
  x0 -= pad; y0 -= pad; x1 += pad; y1 += pad;
  const l = Math.max(4, Math.min(arm, 0.3 * Math.min(x1 - x0, y1 - y0)));
  return [
    [[x0, y0], [x0 + l, y0]], [[x0, y0], [x0, y0 + l]],
    [[x1, y0], [x1 - l, y0]], [[x1, y0], [x1, y0 + l]],
    [[x0, y1], [x0 + l, y1]], [[x0, y1], [x0, y1 - l]],
    [[x1, y1], [x1 - l, y1]], [[x1, y1], [x1, y1 - l]],
  ];
}

// Brackets and a label for each of the nearest `MAX_LABELS` objects. `theme.risk` maps a
// risk level to a colour; `theme.labelBackground` is the label plate colour. `px` is the
// screen's pixels per CSS pixel, so labels keep their size on a large backing store.
export function annotationItems(cam, frame, scene, theme, px = 1) {
  const items = [];
  for (const obj of (frame.objects || []).slice(0, MAX_LABELS)) {
    const shape = objectShape(obj, frame, scene);
    const box = shape && screenBox(cam, shape);
    if (!box || box[2] < 0 || box[0] > cam.width || box[3] < 0 || box[1] > cam.height) continue;
    const [cx, cy] = shape.footprint.reduce(([sx, sy], [x, y]) => [sx + x / shape.footprint.length, sy + y / shape.footprint.length], [0, 0]);
    const depth = toCamera(cam, [cx, cy, 0])[2];
    const color = theme.risk[obj.risk];
    const width = (obj.risk === 2 ? 2.5 : 1.5) * px, size = 12 * px;
    // An extra bot's brackets wear its colour; the label and the glyph still show the risk.
    const stroke = (obj.driver && botColor(obj.id)) || color;
    for (const pts of bracketLines(box, 3 * px, 18 * px)) items.push({ kind: "line", layer: LAYER.LABEL, depth, order: 0, pts, stroke, width });
    const label = labelText(obj), x = (box[0] + box[2]) / 2, y = box[1] - 10 * px;
    items.push({ kind: "text", layer: LAYER.LABEL, depth, order: 1, x, y, text: label, color, size, align: "center", background: theme.labelBackground, risk: obj.risk });
    // The risk shape left of the label, so risk does not rest on colour alone.
    const gx = x - (label.length * 0.55 * size) / 2 - 14 * px;
    items.push({ kind: "poly", layer: LAYER.LABEL, depth, order: 2, pts: riskGlyph(obj.risk, gx, y, 6 * px), fill: color, stroke: theme.labelBackground, glyph: RISK_SHAPES[obj.risk] });
  }
  return items;
}
