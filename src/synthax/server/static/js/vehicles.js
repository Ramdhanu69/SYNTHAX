// Vehicles of a frame as extruded prisms: a body and a cabin, and for the ego a stylized
// model with a light bar. Every part of one vehicle shares its depth, so the painter's
// algorithm (drawlist.sortItems) orders vehicles as wholes. Pure functions, no DOM.

import { LAYER, boxFootprint, groundPoly, prism } from "./drawlist.js";
import { toCamera } from "./projection.js";

export const BODY_HEIGHT = 0.06; // m, at model scale (the car is 0.5 m long)
export const CABIN_HEIGHT = 0.05;

// A box in the vehicle's own frame (x forward, y left), centred at (fx, fy).
function part(pose, fx, fy, hx, hy) {
  const [x, y, yaw] = pose, c = Math.cos(yaw), s = Math.sin(yaw);
  return boxFootprint(x + c * fx - s * fy, y + s * fx + c * fy, hx, hy, yaw);
}

// `style`: body, bodySide, cabin, cabinSide, light (ego only), shadow (a fill or null).
export function carItems(cam, pose, size, style, ego = false) {
  const [hx, hy] = size;
  const depth = toCamera(cam, [pose[0], pose[1], BODY_HEIGHT / 2])[2];
  const items = [];
  if (style.shadow) {
    const shadow = groundPoly(cam, part(pose, -0.02, -0.02, hx * 1.08, hy * 1.15), { fill: style.shadow, shadow: true }, LAYER.MARKING, 0.001);
    if (shadow) items.push(shadow);
  }
  items.push(...prism(cam, part(pose, 0, 0, hx, hy), 0, BODY_HEIGHT, { top: style.body, side: style.bodySide }, 0, depth));
  const cabin = ego ? part(pose, -0.18 * hx, 0, 0.5 * hx, 0.78 * hy) : part(pose, -0.1 * hx, 0, 0.55 * hx, 0.85 * hy);
  items.push(...prism(cam, cabin, BODY_HEIGHT, BODY_HEIGHT + CABIN_HEIGHT, { top: style.cabin, side: style.cabinSide }, 1, depth));
  if (ego && style.light) {
    items.push(...prism(cam, part(pose, 0.92 * hx, 0, 0.06 * hx, 0.8 * hy), BODY_HEIGHT, BODY_HEIGHT + 0.004, { top: style.light, side: style.light }, 2, depth));
  }
  return items;
}

// Every active car in the frame within `range` m of the camera. `styles`: ego and actor.
// Pedestrians (objects of kind pedestrian) are left to people.js.
export function vehicleItems(cam, frame, styles, range = 12) {
  const walkers = new Set((frame.objects || []).filter((o) => o.kind === "pedestrian").map((o) => o.id));
  const items = [];
  for (const v of frame.vehicles) {
    if (!v.active || walkers.has(v.id) || Math.hypot(v.pose[0] - cam.x, v.pose[1] - cam.y) > range) continue;
    const ego = v.kind === "ego";
    items.push(...carItems(cam, v.pose, v.size, ego ? styles.ego : styles.actor, ego));
  }
  return items;
}
