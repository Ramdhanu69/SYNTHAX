// The home screen's tiles (route, colours) and the canvas drawings of the app's screens:
// tile icons and the small animated previews of the Drone and Custom screens. Pure: it
// draws on a 2D context it is given. Every text colour is checked with theme.contrastRatio.

import { contrastRatio } from "./theme.js";

export const TEXT_CONTRAST = 4.5; // WCAG AA, normal text
export const GRAPHIC_CONTRAST = 3; // WCAG AA, icons and other graphics

// ink: titles, text: descriptions and badges, accent: the icon, on the tile's bg.
export const TILES = [
  { id: "car", route: "#/car", bg: "#15314d", ink: "#ffffff", text: "#cfe0f5", accent: "#7fd3ff" },
  { id: "drone", route: "#/drone", bg: "#2b2250", ink: "#ffffff", text: "#ddd3f7", accent: "#c7a6ff" },
  { id: "custom", route: "#/custom", bg: "#163b30", ink: "#ffffff", text: "#cdeee2", accent: "#7fe0b8" },
];

// [label, foreground, background, required ratio] for every colour pair on the tiles.
export function tilePairs(tiles = TILES) {
  return tiles.flatMap((t) => [
    [`${t.id} title`, t.ink, t.bg, TEXT_CONTRAST],
    [`${t.id} text`, t.text, t.bg, TEXT_CONTRAST],
    [`${t.id} icon`, t.accent, t.bg, GRAPHIC_CONTRAST],
  ]);
}

// The pairs that miss their ratio: [label, ratio], empty when all pass.
export function contrastFailures(pairs) {
  return pairs.map(([label, fg, bg, min]) => [label, contrastRatio(fg, bg), min]).filter(([, r, min]) => r < min).map(([l, r]) => [l, r]);
}

function circle(ctx, x, y, r) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, 2 * Math.PI);
}

function lines(ctx, pts) {
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (const [x, y] of pts.slice(1)) ctx.lineTo(x, y);
}

// A tile icon of `kind` ("car", "drone", "custom") in a size x size box at the origin.
export function drawIcon(ctx, kind, size, color, background) {
  const s = size / 100;
  ctx.save();
  ctx.scale(s, s);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  if (kind === "car") {
    lines(ctx, [[10, 66], [12, 50], [28, 46], [40, 32], [66, 32], [80, 46], [90, 50], [90, 66]]);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = background;
    lines(ctx, [[42, 37], [52, 37], [52, 46], [34, 46]]);
    ctx.closePath();
    ctx.fill();
    lines(ctx, [[57, 37], [64, 37], [73, 46], [57, 46]]);
    ctx.closePath();
    ctx.fill();
    for (const x of [28, 72]) {
      ctx.fillStyle = background;
      circle(ctx, x, 66, 11);
      ctx.fill();
      ctx.fillStyle = color;
      circle(ctx, x, 66, 7);
      ctx.fill();
    }
  } else if (kind === "drone") {
    lines(ctx, [[26, 26], [74, 74]]);
    ctx.stroke();
    lines(ctx, [[74, 26], [26, 74]]);
    ctx.stroke();
    for (const [x, y] of [[24, 24], [76, 24], [24, 76], [76, 76]]) {
      circle(ctx, x, y, 14);
      ctx.stroke();
      circle(ctx, x, y, 4);
      ctx.fill();
    }
    circle(ctx, 50, 50, 12);
    ctx.fill();
  } else if (kind === "custom") {
    ctx.lineWidth = 3;
    for (let i = 20; i <= 80; i += 20) {
      lines(ctx, [[i, 14], [i, 86]]);
      ctx.stroke();
      lines(ctx, [[14, i], [86, i]]);
      ctx.stroke();
    }
    ctx.lineWidth = 7;
    ctx.strokeStyle = background;
    lines(ctx, [[22, 78], [22, 48], [58, 48], [58, 22], [80, 22]]);
    ctx.stroke();
    ctx.lineWidth = 5;
    ctx.strokeStyle = color;
    lines(ctx, [[22, 78], [22, 48], [58, 48], [58, 22], [80, 22]]);
    ctx.stroke();
    circle(ctx, 22, 80, 7);
    ctx.fill();
    lines(ctx, [[80, 30], [80, 8], [94, 13], [80, 18]]);
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

// The point at fraction f (0 to 1) of a polyline's length, and the heading there.
export function pointAlong(points, f) {
  const segs = points.slice(1).map((p, i) => Math.hypot(p[0] - points[i][0], p[1] - points[i][1]));
  let left = Math.min(1, Math.max(0, f)) * segs.reduce((a, b) => a + b, 0);
  for (let i = 0; i < segs.length; i++) {
    const [a, b] = [points[i], points[i + 1]];
    if (left <= segs[i] || i === segs.length - 1) {
      const t = segs[i] ? Math.min(1, left / segs[i]) : 0;
      return { x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, heading: Math.atan2(b[1] - a[1], b[0] - a[0]) };
    }
    left -= segs[i];
  }
  return { x: points[0][0], y: points[0][1], heading: 0 };
}

export const PREVIEW = {
  drone: { bg: "#10162a", ground: "#1b2338", pad: "#f0c43c", body: "#e3d4ff", rotor: "#c7a6ff", shadow: "rgba(0,0,0,0.45)" },
  custom: { bg: "#0f1d1a", grid: "#1d3530", block: "#2c4a42", route: "#7fe0b8", car: "#e8edf5", start: "#56b4e9", goal: "#ff7043" },
};

export const DRONE_CYCLE = 8; // s: take off, fly to the far pad, land, and back

// Where the preview drone is at time t (s), in a w x h box: { x, y, lift } (lift 0 on a pad).
export function dronePose(t, w, h) {
  const phase = (((t % DRONE_CYCLE) + DRONE_CYCLE) % DRONE_CYCLE) / DRONE_CYCLE;
  const leg = phase < 0.5 ? phase * 2 : (1 - phase) * 2; // 0 to 1 and back
  const lift = Math.sin(Math.PI * Math.min(1, Math.max(0, (leg - 0.05) / 0.9)));
  const along = 0.5 - 0.5 * Math.cos(Math.PI * leg);
  const ground = h * 0.78;
  return { x: w * (0.22 + 0.56 * along), y: ground - 14 - lift * h * 0.42 + Math.sin(t * 3) * 2 * lift, lift };
}

// One frame of the Drone screen's preview. `c`: bg, ground, pad, body, rotor, shadow.
export function drawDronePreview(ctx, t, w, h, c) {
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, w, h);
  const ground = h * 0.78;
  ctx.fillStyle = c.ground;
  ctx.fillRect(0, ground, w, h - ground);
  ctx.fillStyle = c.pad;
  for (const x of [w * 0.22, w * 0.78]) ctx.fillRect(x - 26, ground - 3, 52, 6);
  const p = dronePose(t, w, h);
  ctx.fillStyle = c.shadow;
  ctx.beginPath();
  ctx.ellipse(p.x, ground, 30 - 12 * p.lift, 5 - 2 * p.lift, 0, 0, 2 * Math.PI);
  ctx.fill();
  ctx.strokeStyle = c.body;
  ctx.lineWidth = 4;
  lines(ctx, [[p.x - 28, p.y], [p.x + 28, p.y]]);
  ctx.stroke();
  ctx.fillStyle = c.body;
  ctx.fillRect(p.x - 10, p.y - 6, 20, 12);
  ctx.strokeStyle = c.rotor;
  ctx.lineWidth = 2;
  const spin = p.lift > 0.02 ? 1 : 0.15;
  for (const x of [p.x - 28, p.x + 28]) {
    const blade = 16 * Math.abs(Math.cos(t * 40 * spin));
    lines(ctx, [[x - blade, p.y - 6], [x + blade, p.y - 6]]);
    ctx.stroke();
  }
}

export const CUSTOM_ROUTE = [[0.12, 0.85], [0.12, 0.5], [0.5, 0.5], [0.5, 0.2], [0.88, 0.2]]; // fractions of the box
export const CUSTOM_CYCLE = 7; // s: draw the route, drive it, pause

// One frame of the Custom screen's preview: a map grid, blocks, a route being drawn and
// then driven. `c`: bg, grid, block, route, car, start, goal.
export function drawCustomPreview(ctx, t, w, h, c) {
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, w, h);
  ctx.strokeStyle = c.grid;
  ctx.lineWidth = 1;
  for (let x = 0; x <= w; x += 20) { lines(ctx, [[x, 0], [x, h]]); ctx.stroke(); }
  for (let y = 0; y <= h; y += 20) { lines(ctx, [[0, y], [w, y]]); ctx.stroke(); }
  ctx.fillStyle = c.block;
  for (const [x, y, bw, bh] of [[0.22, 0.6, 0.2, 0.3], [0.6, 0.32, 0.3, 0.5], [0.22, 0.08, 0.2, 0.3]]) ctx.fillRect(x * w, y * h, bw * w, bh * h);
  const pts = CUSTOM_ROUTE.map(([x, y]) => [x * w, y * h]);
  const phase = ((t % CUSTOM_CYCLE) + CUSTOM_CYCLE) % CUSTOM_CYCLE;
  const drawn = Math.min(1, phase / 2.5), driven = Math.min(1, Math.max(0, (phase - 3) / 3));
  ctx.fillStyle = c.start;
  circle(ctx, pts[0][0], pts[0][1], 6);
  ctx.fill();
  ctx.fillStyle = c.goal;
  const g = pts[pts.length - 1];
  ctx.fillRect(g[0] - 6, g[1] - 6, 12, 12);
  const end = pointAlong(pts, drawn);
  const shown = pts.filter((_, i) => segmentDone(pts, i, drawn));
  ctx.strokeStyle = c.route;
  ctx.lineWidth = 4;
  ctx.setLineDash([10, 6]);
  lines(ctx, [...shown, [end.x, end.y]]);
  ctx.stroke();
  ctx.setLineDash([]);
  if (driven > 0) {
    const car = pointAlong(pts, driven);
    ctx.save();
    ctx.translate(car.x, car.y);
    ctx.rotate(car.heading);
    ctx.fillStyle = c.car;
    ctx.fillRect(-11, -6, 22, 12);
    ctx.restore();
  }
}

// True when vertex i lies within the first fraction f of the route's length.
function segmentDone(points, i, f) {
  const total = points.slice(1).reduce((s, p, k) => s + Math.hypot(p[0] - points[k][0], p[1] - points[k][1]), 0);
  const upTo = points.slice(1, i + 1).reduce((s, p, k) => s + Math.hypot(p[0] - points[k][0], p[1] - points[k][1]), 0);
  return upTo <= f * total;
}
