// Draw lists (drawlist.js) onto a Canvas 2D context, with quality tiers picked by a
// frame-time monitor so a weak integrated GPU keeps a steady frame rate. No WebGL.

export const DPR_CAP = 1.5;
export const SLOW_MS = 25; // above this (smoothed) the view drops to the low tier
export const FAST_MS = 16; // below this for RECOVER_FRAMES frames it goes back up
export const RECOVER_FRAMES = 90;
export const TIERS = {
  high: { name: "high", glow: true, shadows: true, sides: 10, ratioCap: DPR_CAP },
  low: { name: "low", glow: false, shadows: false, sides: 6, ratioCap: 1 },
};

export function pixelRatio(win, tier = TIERS.high) {
  return Math.min(tier.ratioCap, DPR_CAP, (win && win.devicePixelRatio) || 1);
}

// Size the backing store to the element's CSS size times `ratio`; true when it changed.
export function fitCanvas(canvas, ratio) {
  const w = Math.max(1, Math.round(canvas.clientWidth * ratio)), h = Math.max(1, Math.round(canvas.clientHeight * ratio));
  if (canvas.width === w && canvas.height === h) return false;
  canvas.width = w;
  canvas.height = h;
  return true;
}

// Smoothed frame time with hysteresis: `sample(ms)` returns the tier to draw with.
export function makeMonitor(opts = {}) {
  const slow = opts.slow ?? SLOW_MS, fast = opts.fast ?? FAST_MS, recover = opts.recover ?? RECOVER_FRAMES;
  const m = { tier: TIERS.high, ema: null, good: 0 };
  m.sample = (ms) => {
    m.ema = m.ema === null ? ms : m.ema + 0.1 * (ms - m.ema);
    if (m.tier === TIERS.high && m.ema > slow) {
      m.tier = TIERS.low;
      m.good = 0;
    } else if (m.tier === TIERS.low) {
      m.good = m.ema < fast ? m.good + 1 : 0;
      if (m.good >= recover) m.tier = TIERS.high;
    }
    return m.tier;
  };
  return m;
}

const GLOW_BLUR = 10; // px

function setGlow(ctx, state, color) {
  const blur = color ? GLOW_BLUR : 0;
  if (state.blur !== blur || (color && state.glow !== color)) {
    ctx.shadowBlur = blur;
    ctx.shadowColor = color || "transparent";
    state.blur = blur;
    state.glow = color;
  }
}

function path(ctx, pts, close) {
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
  if (close) ctx.closePath();
}

// Draw items in the given order (sort them with drawlist.sortItems first).
export function drawItems(ctx, items, tier = TIERS.high) {
  const state = { blur: -1, glow: null };
  for (const item of items) {
    if (item.shadow && !tier.shadows) continue;
    ctx.globalAlpha = item.alpha ?? 1;
    setGlow(ctx, state, tier.glow ? item.glow : null);
    if (item.kind === "poly") {
      path(ctx, item.pts, true);
      ctx.fillStyle = item.fill;
      ctx.fill();
      if (item.stroke) {
        ctx.strokeStyle = item.stroke;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    } else if (item.kind === "line") {
      ctx.setLineDash(item.dash || []);
      ctx.strokeStyle = item.stroke;
      ctx.lineWidth = item.width || 1;
      ctx.lineCap = "round";
      path(ctx, item.pts, false);
      ctx.stroke();
      if (item.dash) ctx.setLineDash([]);
    } else if (item.kind === "text") {
      drawText(ctx, item);
    }
  }
  ctx.globalAlpha = 1;
  setGlow(ctx, state, null);
}

export function drawText(ctx, item) {
  ctx.font = `600 ${item.size}px system-ui, sans-serif`;
  ctx.textAlign = item.align || "left";
  ctx.textBaseline = "middle";
  if (item.background) {
    const w = ctx.measureText(item.text).width + 8, h = item.size + 6;
    const x = item.align === "center" ? item.x - w / 2 : item.align === "right" ? item.x - w + 4 : item.x - 4;
    ctx.fillStyle = item.background;
    ctx.fillRect(x, item.y - h / 2, w, h);
  }
  ctx.fillStyle = item.color;
  ctx.fillText(item.text, item.x, item.y);
}

// Sky above the horizon row and ground colour below, then the items.
export function renderView(ctx, view, items, tier) {
  const { x, y, width, height, horizon, sky, ground } = view;
  ctx.save();
  ctx.beginPath();
  ctx.rect(x, y, width, height);
  ctx.clip();
  ctx.translate(x, y);
  const h = Math.max(0, Math.min(height, horizon));
  ctx.fillStyle = ground;
  ctx.fillRect(0, 0, width, height);
  if (h > 0) {
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, width, h);
  }
  drawItems(ctx, items, tier);
  ctx.restore();
}
