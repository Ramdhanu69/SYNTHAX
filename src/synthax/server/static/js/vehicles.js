// Vehicles of a frame as small car models: wheels, a body, a tapered cabin, lamps and a
// contact shadow, and for the ego a light bar. Every part of one vehicle shares its depth, so the painter's
// algorithm (drawlist.sortItems) orders vehicles as wholes. Pure functions, no DOM.

import { LAYER, boxFootprint, groundPoly, prism } from "./drawlist.js";
import { toCamera } from "./projection.js";
import { botColor } from "./theme.js";

export const BODY_HEIGHT = 0.06; // m, at model scale (the car is 0.5 m long)
export const CABIN_HEIGHT = 0.05;

// A box in the vehicle's own frame (x forward, y left), centred at (fx, fy).
function part(pose, fx, fy, hx, hy) {
  const [x, y, yaw] = pose, c = Math.cos(yaw), s = Math.sin(yaw);
  return boxFootprint(x + c * fx - s * fy, y + s * fx + c * fy, hx, hy, yaw);
}

export const WHEEL = { radius: 0.024, halfWidth: 0.01, at: 0.62 }; // m; `at`: share of the half length
export const CLEARANCE = 0.012; // m under the body when it has wheels
export const LAMP = { at: 0.55, halfWidth: 0.17, z0: 0.028, z1: 0.044 }; // shares of the half width; m

// `style`: body and cabin colours; with `lit` they are base colours lit per face, else
// bodySide and cabinSide give the side colours. Optional: light (the ego's roof sensor bar),
// wheel, headlight and taillight (lamps that glow), edge (outlines), shadow and shadowSoft
// (a contact shadow under the car, darker inside).
export function carItems(cam, pose, size, style, ego = false) {
  const [hx, hy] = size;
  const depth = toCamera(cam, [pose[0], pose[1], BODY_HEIGHT / 2])[2];
  const solid = (color, side) => (style.lit ? { color, edge: style.edge } : { top: color, side, edge: style.edge });
  const items = [];
  const ground = (fx, fy, gx, gy, fill) => groundPoly(cam, part(pose, fx, fy, gx, gy), { fill, shadow: true }, LAYER.MARKING, 0.001);
  if (style.shadowSoft) items.push(ground(0, 0, hx * 1.3, hy * 1.6, style.shadowSoft));
  if (style.shadow) items.push(ground(-0.02, -0.02, hx * 1.08, hy * 1.15, style.shadow));
  if (style.wheel) {
    for (const fx of [-WHEEL.at * hx, WHEEL.at * hx]) for (const side of [-1, 1]) {
      items.push(...prism(cam, part(pose, fx, side * (hy - WHEEL.halfWidth + 0.004), WHEEL.radius, WHEEL.halfWidth), 0, 2 * WHEEL.radius,
        { color: style.wheel }, -1, depth));
    }
  }
  const z0 = style.wheel ? CLEARANCE : 0;
  items.push(...prism(cam, part(pose, 0, 0, hx, hy), z0, BODY_HEIGHT, solid(style.body, style.bodySide), 0, depth));
  // Lamps on the end the camera sees (drawn after the body, so the far end's would show through).
  const front = Math.cos(pose[2]) * (cam.x - pose[0]) + Math.sin(pose[2]) * (cam.y - pose[1]) > 0;
  const lamp = front ? style.headlight : style.taillight;
  if (lamp) {
    for (const side of [-1, 1]) {
      const fp = part(pose, (front ? 1 : -1) * 0.985 * hx, side * LAMP.at * hy, 0.025 * hx, LAMP.halfWidth * hy);
      for (const it of prism(cam, fp, LAMP.z0, LAMP.z1, { top: lamp, side: lamp }, 0.8, depth)) items.push({ ...it, glow: lamp });
    }
  }
  const cx = ego ? -0.18 * hx : -0.1 * hx, cabin = ego ? part(pose, cx, 0, 0.5 * hx, 0.78 * hy) : part(pose, cx, 0, 0.55 * hx, 0.85 * hy);
  const roof = style.lit ? part(pose, cx - 0.04 * hx, 0, (ego ? 0.36 : 0.4) * hx, (ego ? 0.62 : 0.7) * hy) : cabin;
  items.push(...prism(cam, cabin, BODY_HEIGHT, BODY_HEIGHT + CABIN_HEIGHT, solid(style.cabin, style.cabinSide), 1, depth, roof));
  if (ego && style.light) {
    items.push(...prism(cam, part(pose, 0.92 * hx, 0, 0.06 * hx, 0.8 * hy), BODY_HEIGHT, BODY_HEIGHT + 0.004, { top: style.light, side: style.light }, 2, depth));
  }
  return items.filter(Boolean);
}

// Every active car in the frame within `range` m of the camera. `styles`: ego and actor;
// extra bots get the actor style with their own body colour (theme.js botColor).
// Pedestrians (objects of kind pedestrian) are left to people.js.
export function vehicleItems(cam, frame, styles, range = 12) {
  const walkers = new Set((frame.objects || []).filter((o) => o.kind === "pedestrian").map((o) => o.id));
  const items = [];
  for (const v of frame.vehicles) {
    if (!v.active || walkers.has(v.id) || Math.hypot(v.pose[0] - cam.x, v.pose[1] - cam.y) > range) continue;
    const ego = v.kind === "ego", bot = botColor(v.id);
    items.push(...carItems(cam, v.pose, v.size, ego ? styles.ego : bot ? { ...styles.actor, body: bot } : styles.actor, ego));
  }
  return items;
}
