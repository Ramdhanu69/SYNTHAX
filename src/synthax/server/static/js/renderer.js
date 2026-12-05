// Draw lists (drawlist.js) onto a Canvas 2D context, with quality tiers picked by a
// frame-time monitor so a weak integrated GPU keeps a steady frame rate. No WebGL.

export const DPR_CAP = 1.5;
export const SLOW_MS = 25; // above this (smoothed) the view drops to the low tier
export const FAST_MS = 16; // below this for RECOVER_FRAMES frames it goes back up
export const RECOVER_FRAMES = 90;
// The effects tier: glow, soft shadows, outlines, the asphalt texture and window rows are
// the extras the low tier drops.
export const TIERS = {
  high: { name: "high", glow: true, shadows: true, edges: true, textures: true, sides: 10, ratioCap: DPR_CAP },
  low: { name: "low", glow: false, shadows: false, edges: false, textures: false, sides: 6, ratioCap: 1 },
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

// The live demo view draws into a fixed backing store, scaled to the window with CSS.
export const RESOLUTIONS = {
  full: { name: "1080p", width: 1920, height: 1080 },
  reduced: { name: "720p", width: 1280, height: 720 },
};
export const RES_HOLD_FRAMES = 60; // slow frames, with effects already off, before the resolution drops
export const QUALITY_MODES = ["auto", "high", "fast"];
export const QUALITY_KEY = "synthax.quality";

// The largest `aspect` rectangle centred in a width x height box: { left, top, width, height }.
export function letterbox(width, height, aspect = 16 / 9) {
  const w = Math.max(1, Math.min(width, height * aspect)), h = Math.max(1, w / aspect);
  return { left: (width - w) / 2, top: (height - h) / 2, width: w, height: h };
}

// Set the backing store to a resolution; true when it changed.
export function fitFixed(canvas, res) {
  if (canvas.width === res.width && canvas.height === res.height) return false;
  canvas.width = res.width;
  canvas.height = res.height;
  return true;
}

// Quality for a mode: "high" keeps 1080p with effects, "fast" 720p without, "auto" starts
// high and steps down on a smoothed frame time above `slow` ms: effects off first, then
// 720p once it stays slow for `hold` frames. After `recover` fast frames it steps back up,
// resolution first. `sample(ms)` updates `res` (RESOLUTIONS) and `effects` (TIERS).
export function makeQuality(mode = "auto", opts = {}) {
  const slow = opts.slow ?? SLOW_MS, fast = opts.fast ?? FAST_MS;
  const recover = opts.recover ?? RECOVER_FRAMES, hold = opts.hold ?? RES_HOLD_FRAMES;
  const fixed = mode === "high" || mode === "fast";
  const q = {
    mode: QUALITY_MODES.includes(mode) ? mode : "auto",
    res: mode === "fast" ? RESOLUTIONS.reduced : RESOLUTIONS.full,
    effects: mode === "fast" ? TIERS.low : TIERS.high,
    ema: null, slowFrames: 0, good: 0,
  };
  q.sample = (ms) => {
    if (fixed) return q;
    q.ema = q.ema === null ? ms : q.ema + 0.1 * (ms - q.ema);
    if (q.ema > slow) {
      q.good = 0;
      if (q.effects === TIERS.high) {
        q.effects = TIERS.low;
        q.slowFrames = 0;
      } else if (q.res === RESOLUTIONS.full && ++q.slowFrames >= hold) {
        q.res = RESOLUTIONS.reduced;
        q.slowFrames = 0;
      }
    } else {
      q.slowFrames = 0;
      q.good = q.ema < fast ? q.good + 1 : 0;
      if (q.good >= recover) {
        if (q.res === RESOLUTIONS.reduced) q.res = RESOLUTIONS.full;
        else q.effects = TIERS.high;
        q.good = 0;
      }
    }
    return q;
  };
  return q;
}

// The stored quality mode; "auto" when none is stored or storage is blocked.
export function loadQuality(win) {
  try {
    const mode = win.localStorage.getItem(QUALITY_KEY);
    return QUALITY_MODES.includes(mode) ? mode : "auto";
  } catch {
    return "auto";
  }
}

// Store the quality mode; false when storage is blocked (the mode still applies this time).
export function saveQuality(win, mode) {
  try {
    win.localStorage.setItem(QUALITY_KEY, mode);
    return true;
  } catch {
    return false;
  }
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

export const EDGE_WIDTH = 1; // px, solids' outlines

// A small tile of speckles for the road surface, made once (it needs a document).
export const ASPHALT_TILE = 96; // px
export function makeAsphaltTile(doc, size = ASPHALT_TILE) {
  const canvas = doc.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  let seed = 12345;
  const rand = () => (seed = (Math.imul(seed, 1103515245) + 12345) >>> 0) / 4294967296; // fixed: the same tile every time
  for (let i = 0; i < size * size * 0.12; i++) {
    const light = rand() < 0.5;
    ctx.fillStyle = light ? `rgba(255,255,255,${0.03 + rand() * 0.05})` : `rgba(0,0,0,${0.08 + rand() * 0.1})`;
    ctx.fillRect(Math.floor(rand() * size), Math.floor(rand() * size), 1 + Math.floor(rand() * 2), 1);
  }
  return canvas;
}

// Draw items in the given order (sort them with drawlist.sortItems first). `patterns` maps
// an item's texture name to a canvas pattern.
export function drawItems(ctx, items, tier = TIERS.high, patterns = null) {
  const state = { blur: -1, glow: null };
  for (const item of items) {
    if (item.shadow && !tier.shadows) continue;
    ctx.globalAlpha = item.alpha ?? 1;
    setGlow(ctx, state, tier.glow ? item.glow : null);
    if (item.kind === "poly") {
      path(ctx, item.pts, true);
      ctx.fillStyle = item.fill;
      ctx.fill();
      if (item.texture && tier.textures && patterns && patterns[item.texture]) {
        ctx.fillStyle = patterns[item.texture];
        ctx.fill();
      }
      if (item.stroke || (item.edge && tier.edges)) {
        ctx.strokeStyle = item.stroke || item.edge;
        ctx.lineWidth = EDGE_WIDTH;
        ctx.stroke();
      }
    } else if (item.kind === "polys") {
      ctx.beginPath();
      for (const pts of item.polys) {
        ctx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
        ctx.closePath();
      }
      ctx.fillStyle = item.fill;
      ctx.fill();
    } else if (item.kind === "band") {
      const g = ctx.createLinearGradient(0, item.y, 0, item.y + item.height);
      g.addColorStop(0, item.color);
      g.addColorStop(1, item.clear);
      ctx.fillStyle = g;
      ctx.fillRect(0, item.y, item.width, item.height);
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

// Sky above the horizon row (a gradient into `glow` at the horizon, when given) and ground
// colour below, then the items.
export function renderView(ctx, view, items, tier) {
  const { x, y, width, height, horizon, sky, ground, glow } = view;
  ctx.save();
  ctx.beginPath();
  ctx.rect(x, y, width, height);
  ctx.clip();
  ctx.translate(x, y);
  const h = Math.max(0, Math.min(height, horizon));
  ctx.fillStyle = ground;
  ctx.fillRect(0, 0, width, height);
  if (h > 0) {
    if (glow) {
      const g = ctx.createLinearGradient(0, Math.min(0, horizon - height), 0, horizon);
      g.addColorStop(0, sky);
      g.addColorStop(1, glow);
      ctx.fillStyle = g;
    } else {
      ctx.fillStyle = sky;
    }
    ctx.fillRect(0, 0, width, h);
  }
  drawItems(ctx, items, tier, view.patterns);
  ctx.restore();
}
