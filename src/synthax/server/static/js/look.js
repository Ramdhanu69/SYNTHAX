// Light and air for the demo view: per-face lighting from one sun direction and distance
// fog that blends colours toward the horizon glow by depth. Pure; colours are "#rrggbb".

const unit = (v) => { const n = Math.hypot(...v); return v.map((x) => x / n); };

export const SUN = unit([-0.45, -0.6, 0.75]); // toward the sun: low in the south-west
export const AMBIENT = 0.55;
export const DIFFUSE = 0.5;
const TOP = AMBIENT + DIFFUSE * SUN[2]; // an upward face keeps its colour exactly

// The brightness factor of a face with outward normal n (any length): 1 for a roof, less
// for faces turned from the sun, at least AMBIENT / TOP.
export function lightFactor(nx, ny, nz) {
  const len = Math.hypot(nx, ny, nz) || 1;
  const dot = (nx * SUN[0] + ny * SUN[1] + nz * SUN[2]) / len;
  return (AMBIENT + DIFFUSE * Math.max(0, dot)) / TOP;
}

function rgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function hex([r, g, b]) {
  const c = (v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0");
  return "#" + c(r) + c(g) + c(b);
}

const cache = new Map(); // shade and fog run for every face of every frame

// A colour scaled by a brightness factor (clamped to white).
export function shade(color, factor) {
  if (factor === 1) return color;
  const key = color + "*" + Math.round(factor * 256);
  let out = cache.get(key);
  if (!out) {
    out = hex(rgb(color).map((v) => v * Math.round(factor * 256) / 256));
    if (cache.size > 4096) cache.clear();
    cache.set(key, out);
  }
  return out;
}

export function mix(a, b, t) {
  if (t <= 0) return a;
  if (t >= 1) return b;
  const key = a + b + Math.round(t * 64);
  let out = cache.get(key);
  if (!out) {
    const q = Math.round(t * 64) / 64, ca = rgb(a), cb = rgb(b);
    out = hex(ca.map((v, i) => v + (cb[i] - v) * q));
    if (cache.size > 4096) cache.clear();
    cache.set(key, out);
  }
  return out;
}

// How much fog covers something at a camera depth: 0 up to `near` m, rising linearly to
// `max` at `far` m. `fog`: { color, near, far, max }.
export function fogAmount(depth, fog) {
  return fog.max * Math.min(1, Math.max(0, (depth - fog.near) / (fog.far - fog.near)));
}

export function fogColor(color, depth, fog) {
  return mix(color, fog.color, fogAmount(depth, fog));
}

// Fog the fills and strokes of solids and ground markings in place (labels, overlays and
// the ground itself stay clear: the horizon band fogs the ground).
export function applyFog(items, fog, layers) {
  for (const item of items) {
    if (!layers.includes(item.layer) || !(item.depth > fog.near)) continue;
    if (item.fill && item.fill[0] === "#") item.fill = fogColor(item.fill, item.depth, fog);
    if (item.stroke && item.stroke[0] === "#") item.stroke = fogColor(item.stroke, item.depth, fog);
  }
  return items;
}
