// The demo view's dark palette, risk colours and shapes, colour checks (WCAG contrast,
// colour-vision deficiency) and the reduced-motion preference. Every colour of the view
// comes from THEME.

export const THEME = {
  sky: "#060a12", // the top of the sky, fading into skyGlow at the horizon
  skyGlow: "#34465f",
  horizonGround: "#1c2330",
  // Distance fog (look.js): toward the horizon glow from `near` to `far` metres of depth.
  fog: { color: "#2c3b51", near: 3, far: 11, max: 0.8 },
  scene: {
    ground: "#272e3b", road: "#1b2029", laneLine: "#c9d3e3", lit: true, edge: "#0a0d13",
    obstacleTop: "#56607a", obstacleSide: "#3d4559", wallTop: "#4d576c", wallSide: "#353d4f",
    kerb: "#9099aa", buildings: ["#4c5a74", "#5b5269", "#45616b"], window: "#f2cf7a",
  },
  cars: {
    ego: {
      lit: true, body: "#e8edf5", cabin: "#26344a", light: "#7fd3ff", wheel: "#14171d", headlight: "#fff1c9", taillight: "#ff4b4b",
      edge: "#0a0d13", shadow: "rgba(0,0,0,0.45)", shadowSoft: "rgba(0,0,0,0.22)",
    },
    actor: {
      lit: true, body: "#8f9bb0", cabin: "#2b3444", wheel: "#14171d", headlight: "#fff1c9", taillight: "#ff4b4b",
      edge: "#0a0d13", shadow: "rgba(0,0,0,0.4)", shadowSoft: "rgba(0,0,0,0.2)",
    },
  },
  figures: {
    pedestrian: { body: "#c7a6ff", bodySide: "#9a7ad6", head: "#e3d4ff" },
    pole: { top: "#9aa6ba", side: "#6f7b8f" },
  },
  overlay: { route: "#3fa9ff", stopLine: "#f2f5fa", zone: "#f0c43c", zoneEdge: "#f0c43c" },
  // Risk 0, 1, 2 (low, caution, danger): sky blue, yellow and vermillion from the
  // Okabe-Ito set, told apart by shape too (RISK_SHAPES).
  risk: ["#56b4e9", "#f0e442", "#ff7043"],
  labelBackground: "rgba(8,11,17,0.88)",
  // Extra junction bots extra1 to extra4: orange, bluish green, reddish purple and blue
  // (Okabe-Ito), on their car bodies, their brackets and their HUD rows.
  bots: ["#e69f00", "#009e73", "#cc79a7", "#0072b2"],
  hud: {
    text: "#eef2f8", muted: "#b9c3d3", accent: "#3fa9ff", track: "#2a3344", panel: "rgba(8,11,17,0.86)",
    danger: "#b3261e", success: "#1f6f43", bannerText: "#ffffff",
  },
};

// The colour of an extra bot (id extra1, extra2, ...), or null for any other vehicle.
export function botColor(id, theme = THEME) {
  const m = /^extra([1-9])$/.exec(id || "");
  return m ? theme.bots[(Number(m[1]) - 1) % theme.bots.length] : null;
}

export const RISK_SHAPES = ["circle", "triangle", "diamond"];
export const RISK_NAMES = ["low", "caution", "danger"];

// A risk glyph centred at (x, y) with radius r: a 12-gon circle, a triangle or a diamond.
export function riskGlyph(risk, x, y, r) {
  const n = { circle: 12, triangle: 3, diamond: 4 }[RISK_SHAPES[risk]];
  return Array.from({ length: n }, (_, i) => {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
    return [x + r * Math.cos(a), y + r * Math.sin(a)];
  });
}

// [r, g, b, a] (0-255, alpha 0-1) of "#rrggbb" or "rgba(r,g,b,a)".
export function parseColor(c) {
  const hex = /^#([0-9a-f]{6})$/i.exec(c);
  if (hex) return [0, 2, 4].map((i) => parseInt(hex[1].slice(i, i + 2), 16)).concat(1);
  const rgba = /^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)$/.exec(c);
  if (rgba) return [Number(rgba[1]), Number(rgba[2]), Number(rgba[3]), rgba[4] === undefined ? 1 : Number(rgba[4])];
  throw new Error(`not a colour: ${c}`);
}

// A translucent colour painted over an opaque one, as "#rrggbb".
export function over(top, under) {
  const t = parseColor(top), u = parseColor(under);
  return "#" + [0, 1, 2].map((i) => Math.round(t[i] * t[3] + u[i] * (1 - t[3])).toString(16).padStart(2, "0")).join("");
}

function linear(v) {
  v /= 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

export function luminance(c) {
  const [r, g, b] = parseColor(c);
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

// The WCAG 2 contrast ratio of two opaque colours, 1 to 21.
export function contrastRatio(a, b) {
  const la = luminance(a), lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

// Vienot, Brettel and Mollon (1999) dichromat simulation in linear RGB.
const CVD = {
  protanopia: [[0.11238, 0.88762, 0], [0.11238, 0.88762, 0], [0.00401, -0.00401, 1]],
  deuteranopia: [[0.29275, 0.70725, 0], [0.29275, 0.70725, 0], [-0.02234, 0.02234, 1]],
};

// The colour as a dichromat sees it, as linear RGB [0-1, 0-1, 0-1].
export function simulateCvd(c, type) {
  const rgb = parseColor(c).slice(0, 3).map(linear);
  return CVD[type].map((row) => Math.min(1, Math.max(0, row[0] * rgb[0] + row[1] * rgb[1] + row[2] * rgb[2])));
}

// Every text colour of the view with the background it is drawn on. Translucent plates are
// checked over the lightest scene colour that can show through them (the ego's body).
export function textPairs(theme = THEME) {
  const lightest = theme.cars.ego.body;
  const plate = (c) => over(c, lightest);
  return [
    ["HUD text", theme.hud.text, plate(theme.hud.panel)],
    ["HUD muted text", theme.hud.muted, plate(theme.hud.panel)],
    ["banner on danger", theme.hud.bannerText, theme.hud.danger],
    ["banner on success", theme.hud.bannerText, theme.hud.success],
    ...theme.risk.map((c, i) => [`${RISK_NAMES[i]} label`, c, plate(theme.labelBackground)]),
  ];
}

// True when the viewer asked the system for less motion.
export function prefersReducedMotion(win) {
  return Boolean(win && typeof win.matchMedia === "function" && win.matchMedia("(prefers-reduced-motion: reduce)").matches);
}
