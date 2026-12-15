// The demo view's HUD: a speed arc, the intent arrow, the gap to the nearest object ahead,
// the driver's status, a collision banner, the simulation time and a row per extra bot. The formatting and
// geometry are pure; drawHud paints them onto a Canvas 2D context.

import { botColor } from "./theme.js";

export const TOP_SPEED = 1.5; // m/s, the car's top speed
export const ARC_START = 0.75 * Math.PI, ARC_SWEEP = 1.5 * Math.PI; // a 270 degree gauge

export function formatSpeed(mps) {
  return mps === null || mps === undefined ? "-" : Math.max(0, mps).toFixed(2);
}

export function speedFraction(mps, top = TOP_SPEED) {
  return Math.max(0, Math.min(1, (mps || 0) / top));
}

// [start, end] angles of the filled part of the gauge (canvas angles, clockwise).
export function speedArc(fraction) {
  return [ARC_START, ARC_START + ARC_SWEEP * Math.max(0, Math.min(1, fraction))];
}

export function formatTime(seconds) {
  if (seconds === null || seconds === undefined) return "-";
  if (seconds < 60) return seconds.toFixed(1) + " s";
  const m = Math.floor(seconds / 60), s = seconds - 60 * m;
  return `${m}:${s < 10 ? "0" : ""}${s.toFixed(1)}`;
}

// The nearest detected object in front of the ego (ego-frame x > 0), or null.
export function gapAhead(objects) {
  const ahead = (objects || []).filter((o) => o.position[0] > 0);
  return ahead.length ? ahead.reduce((a, b) => (b.distance < a.distance ? b : a)) : null;
}

export function formatGap(objects) {
  const o = gapAhead(objects);
  return o ? `gap ${o.distance.toFixed(2)} m (${o.kind})` : "gap clear";
}

// An arrow glyph in a unit box (x right, y down), for straight, left or right.
export function intentArrow(intent) {
  if (intent === "left") return [[0.65, 1], [0.65, 0.45], [0.3, 0.45], [0.3, 0.3], [0, 0.55], [0.3, 0.8], [0.3, 0.65], [0.85, 0.65], [0.85, 1]];
  if (intent === "right") return intentArrow("left").map(([x, y]) => [1 - x, y]);
  if (intent === "straight") return [[0.4, 1], [0.4, 0.35], [0.2, 0.35], [0.5, 0], [0.8, 0.35], [0.6, 0.35], [0.6, 1]];
  return null;
}

// The banner over the view, or null: a collision outranks arriving; an attempt that ends with neither ran out of time.
export function bannerText(frame) {
  const h = frame.hud || {};
  if (h.collided_with) return { text: `COLLISION with ${h.collided_with}`, danger: true };
  if (h.success) return { text: "ARRIVED", danger: false };
  if (frame.done) return { text: "TIME OUT", danger: true };
  return null;
}

export function hudModel(frame) {
  const h = frame.hud || {};
  const speed = h.speed ?? (frame.ego && frame.ego.speed);
  return {
    speed: formatSpeed(speed),
    fraction: speedFraction(speed),
    time: formatTime(h.time ?? frame.time),
    gap: formatGap(frame.objects),
    status: frame.driver_status || "",
    intent: h.intent || null,
    banner: bannerText(frame),
    tries: frame.tries || null, // Keep trying: { attempt, tally } texts, set by demoview.js
    bots: (frame.bots || []).map((b) => ({ text: botText(b), color: botColor(b.id) })),
  };
}

// An extra bot's HUD row: "extra1 · path · following the route".
export function botText(bot) {
  return `${bot.id} · ${bot.driver} · ${bot.status}`;
}

// `theme`: text, muted, accent, track, panel, danger, success. Draws in CSS pixels of a
// `width` x `height` view whose origin is the context's current origin.
export function drawHud(ctx, frame, width, height, theme) {
  const m = hudModel(frame);
  const r = 34, cx = 16 + r, cy = height - 16 - r;
  ctx.save();
  ctx.globalAlpha = 1;
  ctx.shadowBlur = 0;
  ctx.fillStyle = theme.panel;
  ctx.beginPath();
  ctx.arc(cx, cy, r + 10, 0, 2 * Math.PI);
  ctx.fill();
  ctx.lineCap = "round";
  ctx.lineWidth = 6;
  ctx.strokeStyle = theme.track;
  ctx.beginPath();
  ctx.arc(cx, cy, r, ARC_START, ARC_START + ARC_SWEEP);
  ctx.stroke();
  const [a0, a1] = speedArc(m.fraction);
  if (a1 > a0) {
    ctx.strokeStyle = theme.accent;
    ctx.beginPath();
    ctx.arc(cx, cy, r, a0, a1);
    ctx.stroke();
  }
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = theme.text;
  ctx.font = "700 18px system-ui, sans-serif";
  ctx.fillText(m.speed, cx, cy - 2);
  ctx.fillStyle = theme.muted;
  ctx.font = "600 11px system-ui, sans-serif";
  ctx.fillText("m/s", cx, cy + 15);

  const arrow = intentArrow(m.intent);
  if (arrow) {
    const s = 30, ax = cx + r + 22, ay = cy - s / 2;
    ctx.fillStyle = theme.text;
    ctx.beginPath();
    arrow.forEach(([x, y], i) => (i ? ctx.lineTo(ax + x * s, ay + y * s) : ctx.moveTo(ax + x * s, ay + y * s)));
    ctx.closePath();
    ctx.fill();
  }

  ctx.textAlign = "left";
  ctx.font = "600 13px system-ui, sans-serif";
  const tx = cx + r + 64;
  const plate = Math.max(ctx.measureText(m.status).width, ctx.measureText(m.gap).width) + 16;
  ctx.fillStyle = theme.panel;
  ctx.fillRect(tx - 8, cy - 22, plate, 44);
  ctx.fillStyle = theme.text;
  if (m.status) ctx.fillText(m.status, tx, cy - 10);
  ctx.fillStyle = theme.muted;
  ctx.fillText(m.gap, tx, cy + 10);
  ctx.textAlign = "right";
  const tw = ctx.measureText(m.time).width + 16;
  ctx.fillStyle = theme.panel;
  ctx.fillRect(width - 8 - tw, 8, tw, 24);
  ctx.fillStyle = theme.text;
  ctx.fillText(m.time, width - 16, 20);

  // Keep trying, top right under the time: the attempt, then the tally.
  if (m.tries) {
    const lines = [m.tries.attempt, m.tries.tally], w = Math.max(...lines.map((s) => ctx.measureText(s).width)) + 16;
    ctx.fillStyle = theme.panel;
    ctx.fillRect(width - 8 - w, 38, w, 44);
    ctx.fillStyle = theme.text;
    ctx.fillText(lines[0], width - 16, 50);
    ctx.fillStyle = theme.muted;
    ctx.fillText(lines[1], width - 16, 70);
  }

  // Extra bots, top left: a swatch of the bot's colour, then its row.
  ctx.textAlign = "left";
  m.bots.forEach((b, i) => {
    const y = 20 + i * 24, w = ctx.measureText(b.text).width + 34;
    ctx.fillStyle = theme.panel;
    ctx.fillRect(8, y - 12, w, 22);
    ctx.fillStyle = b.color;
    ctx.fillRect(16, y - 6, 10, 10);
    ctx.fillStyle = theme.text;
    ctx.fillText(b.text, 32, y);
  });

  if (m.banner) {
    ctx.font = "800 20px system-ui, sans-serif";
    const w = ctx.measureText(m.banner.text).width + 32;
    ctx.fillStyle = m.banner.danger ? theme.danger : theme.success;
    ctx.fillRect((width - w) / 2, 14, w, 34);
    ctx.fillStyle = theme.bannerText;
    ctx.textAlign = "center";
    ctx.fillText(m.banner.text, width / 2, 31);
  }
  ctx.restore();
  return m;
}
