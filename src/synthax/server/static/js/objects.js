// Detected objects for replayed frames: the same computation as the server's
// synthax.server.frames.detect_objects (and its thresholds), for traces that keep poses only.

export const DETECT_RANGE = 6.0; // m
export const HORIZON = 5.0; // s
export const DANGER = 0.5, DANGER_TIME = 2.0;
export const CAUTION = 1.0, CAUTION_TIME = 4.0;
export const MAP_TAGS = ["boundary", "building"];

const r4 = (x) => Math.round(x * 1e4) / 1e4;

// ego: world [x, y, yaw, vx, vy]; others: world [id, kind, x, y, vx, vy].
export function detectObjects(ego, others) {
  const [x, y, yaw, vx, vy] = ego, c = Math.cos(yaw), s = Math.sin(yaw);
  const out = [];
  for (const [id, kind, ox, oy, ovx, ovy] of others) {
    const dx = ox - x, dy = oy - y, dvx = ovx - vx, dvy = ovy - vy;
    const rx = c * dx + s * dy, ry = -s * dx + c * dy, rvx = c * dvx + s * dvy, rvy = -s * dvx + c * dvy;
    const distance = Math.hypot(rx, ry);
    if (distance > DETECT_RANGE) continue;
    const v2 = rvx * rvx + rvy * rvy;
    const tca = v2 < 1e-9 ? 0 : Math.min(HORIZON, Math.max(0, -(rx * rvx + ry * rvy) / v2));
    const dca = Math.hypot(rx + rvx * tca, ry + rvy * tca);
    const risk = dca < DANGER && tca <= DANGER_TIME ? 2 : dca < CAUTION && tca <= CAUTION_TIME ? 1 : 0;
    out.push({ id, kind, position: [r4(rx), r4(ry)], velocity: [r4(rvx), r4(rvy)], distance: r4(distance), tca: r4(tca), dca: r4(dca), risk });
  }
  return out.sort((a, b) => a.distance - b.distance);
}

// The point of an obstacle footprint (scene payload form) nearest (x, y).
export function nearestPoint(o, x, y) {
  const [cx, cy] = o.center;
  if (o.shape === "cylinder") {
    const d = Math.hypot(x - cx, y - cy), k = d <= o.radius ? 0 : (d - o.radius) / d;
    return [x - (x - cx) * k, y - (y - cy) * k];
  }
  const yaw = o.yaw || 0, c = Math.cos(yaw), s = Math.sin(yaw);
  let lx = c * (x - cx) + s * (y - cy), ly = -s * (x - cx) + c * (y - cy);
  const [hx, hy] = o.half_extents;
  lx = Math.min(hx, Math.max(-hx, lx));
  ly = Math.min(hy, Math.max(-hy, ly));
  return [cx + c * lx - s * ly, cy + s * lx + c * ly];
}
