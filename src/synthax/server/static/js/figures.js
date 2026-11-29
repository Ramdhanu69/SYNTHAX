// Pedestrians and poles as cylinders: a pedestrian is a body cylinder under a narrower
// head cylinder (a capsule outline at this size), a pole is a cylinder obstacle of the
// scene. Pure functions, no DOM.

import { circleFootprint, prism } from "./drawlist.js";
import { toCamera } from "./projection.js";

export const PEDESTRIAN = { radius: 0.06, height: 0.22, head: 0.04, headHeight: 0.06 }; // m, model scale
export const POLE_HEIGHT = 0.6; // m at most

// `style`: body, bodySide, head; `sides` is the polygon count (fewer on low quality).
export function pedestrianItems(cam, x, y, style, sides = 10) {
  const p = PEDESTRIAN;
  const depth = toCamera(cam, [x, y, p.height / 2])[2];
  return [
    ...prism(cam, circleFootprint(x, y, p.radius, sides), 0, p.height, { top: style.body, side: style.bodySide }, 0, depth),
    ...prism(cam, circleFootprint(x, y, p.head, sides), p.height, p.height + p.headHeight, { top: style.head, side: style.head }, 1, depth),
  ];
}

export function poleItems(cam, obstacle, style, sides = 10) {
  const [x, y] = obstacle.center;
  const h = Math.min(obstacle.height ?? POLE_HEIGHT, POLE_HEIGHT);
  return prism(cam, circleFootprint(x, y, obstacle.radius, sides), 0, h, { top: style.top, side: style.side });
}

// Every pedestrian of the frame (vehicles whose detected kind is pedestrian) and every
// cylinder obstacle of the scene within `range` m.
export function figureItems(cam, frame, scene, styles, sides = 10, range = 12) {
  const walkers = new Set((frame.objects || []).filter((o) => o.kind === "pedestrian").map((o) => o.id));
  const close = (x, y) => Math.hypot(x - cam.x, y - cam.y) <= range;
  const items = [];
  for (const v of frame.vehicles) {
    if (v.active && walkers.has(v.id) && close(v.pose[0], v.pose[1])) items.push(...pedestrianItems(cam, v.pose[0], v.pose[1], styles.pedestrian, sides));
  }
  for (const o of scene.obstacles) {
    if (o.shape === "cylinder" && close(o.center[0], o.center[1])) items.push(...poleItems(cam, o, styles.pole, sides));
  }
  return items;
}
