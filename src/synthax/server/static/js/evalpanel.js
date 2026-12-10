// The evaluation panel's logic: the job request, progress, number formats and the result
// bars with their Wilson intervals. Pure apart from drawing on a given 2D context.
//
// Each model has a colour from the Okabe-Ito palette (safe for colour-blind readers) and
// also its own fill pattern, so bars stay apart in greyscale too.

export const SERIES = [
  { color: "#0072B2", pattern: "solid" },
  { color: "#E69F00", pattern: "stripes" },
  { color: "#009E73", pattern: "dots" },
  { color: "#CC79A7", pattern: "cross" },
];
export const MAX_MODELS = 4;
export const MAX_EPISODES = 200;
export const ROW = 34; // px per model in the bar chart
export const LABEL = 96; // px for the model names
export const TILE = 8; // px, pattern tile size

export function pct(x, digits = 0) {
  return x === null || x === undefined || !Number.isFinite(x) ? "-" : (100 * x).toFixed(digits) + "%";
}

export function interval(ci) {
  return ci ? `${pct(ci[0])} to ${pct(ci[1])}` : "-";
}

export function formatP(p) {
  if (p === null || p === undefined) return "-";
  return p < 0.001 ? "p < 0.001" : `p = ${p.toFixed(3)}`;
}

function points(x) {
  const v = Math.round(100 * x);
  return (v > 0 ? "+" : v < 0 ? "−" : "±") + Math.abs(v);
}

// "B vs A: +20 points (-20 to +60), p = 0.188" for a comparison of the job view.
export function formatComparison(c) {
  if (!c.seeds) return `${c.b} vs ${c.a}: no paired seeds yet`;
  return `${c.b} vs ${c.a}: ${points(c.diff)} points (${points(c.diff_ci[0])} to ${points(c.diff_ci[1])}), ` +
    `one-sided ${formatP(c.p_b_better)} that ${c.b} succeeds more; ${c.only_b} seeds only ${c.b}, ${c.only_a} only ${c.a}`;
}

// The POST /api/eval body from the form's values; throws with a message for bad ones.
export function jobRequest({ models, scene, trafficLevel, episodes, seedStart, world }) {
  if (!models.length || models.length > MAX_MODELS) throw new Error(`choose 1 to ${MAX_MODELS} models`);
  if (!Number.isInteger(episodes) || episodes < 1 || episodes > MAX_EPISODES) throw new Error(`episodes must be 1 to ${MAX_EPISODES}`);
  if (!Number.isInteger(seedStart) || seedStart < 0 || seedStart + episodes - 1 > 2147483647) throw new Error("the first seed must be a whole number from 0");
  const body = { models, scene, episodes, seed_start: seedStart, world };
  if (scene === "junction" && trafficLevel !== "mixed") body.traffic_level = Number(trafficLevel);
  return body;
}

export function progress(view) {
  const { done, total } = view.progress;
  return total ? done / total : 0;
}

// One row per model, in the job's order, with what the panel shows.
export function resultRows(view) {
  return view.spec.models.map((model, i) => {
    const r = view.results[model] || { episodes: 0 };
    return {
      model, i, n: r.episodes, rate: r.success_rate ?? null, ci: r.success_ci || null,
      text: r.episodes
        ? `${pct(r.success_rate)} success (${interval(r.success_ci)}), ${pct(r.collision_rate)} collision, ` +
          `${pct(r.timeout_rate)} timeout${r.error_rate ? `, ${pct(r.error_rate)} error` : ""}; ` +
          `${r.mean_steps.toFixed(0)} steps on average, min clearance ${r.min_clearance === null ? "n/a (no other vehicles)" : r.min_clearance.toFixed(2) + " m"}; n = ${r.episodes}`
        : "no episodes yet",
    };
  });
}

// Pixels of one bar: the bar from x0, and the interval's whisker; all within [x0, x0 + width].
export function barGeometry(rate, ci, x0, width) {
  const at = (v) => x0 + width * Math.min(1, Math.max(0, v));
  return { x: x0, w: rate === null ? 0 : at(rate) - x0, lo: ci ? at(ci[0]) : null, hi: ci ? at(ci[1]) : null };
}

export function chartHeight(rows) {
  return rows.length * ROW + 18;
}

// One pattern tile (TILE x TILE) for createPattern.
export function drawTile(ctx, { color, pattern }) {
  ctx.fillStyle = pattern === "solid" ? color : "#ffffff";
  ctx.fillRect(0, 0, TILE, TILE);
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  if (pattern === "stripes") {
    ctx.beginPath();
    ctx.moveTo(0, TILE); ctx.lineTo(TILE, 0);
    ctx.moveTo(-2, 2); ctx.lineTo(2, -2);
    ctx.moveTo(TILE - 2, TILE + 2); ctx.lineTo(TILE + 2, TILE - 2);
    ctx.stroke();
  } else if (pattern === "dots") {
    ctx.beginPath();
    ctx.arc(TILE / 2, TILE / 2, 2.2, 0, 2 * Math.PI);
    ctx.fill();
  } else if (pattern === "cross") {
    ctx.fillRect(0, TILE / 2 - 1, TILE, 2);
    ctx.fillRect(TILE / 2 - 1, 0, 2, TILE);
  }
}

// The bar chart of success rates: `fills[i]` is the fill (a pattern) of model i.
export function drawBars(ctx, rows, width, fills, ink = "#1d2330") {
  const plot = width - LABEL - 8;
  ctx.clearRect(0, 0, width, chartHeight(rows));
  ctx.font = "12px system-ui, sans-serif";
  ctx.textBaseline = "middle";
  for (const row of rows) {
    const y = row.i * ROW + 4, g = barGeometry(row.rate, row.ci, LABEL, plot);
    ctx.fillStyle = ink;
    ctx.fillText(row.model.length > 14 ? row.model.slice(0, 13) + "…" : row.model, 0, y + 11);
    ctx.strokeStyle = ink;
    ctx.lineWidth = 1;
    ctx.strokeRect(LABEL + 0.5, y + 0.5, plot, 22);
    ctx.fillStyle = fills[row.i % fills.length];
    ctx.fillRect(LABEL, y, g.w, 23);
    if (g.lo !== null) {
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(g.lo, y + 11); ctx.lineTo(g.hi, y + 11);
      ctx.moveTo(g.lo, y + 5); ctx.lineTo(g.lo, y + 17);
      ctx.moveTo(g.hi, y + 5); ctx.lineTo(g.hi, y + 17);
      ctx.stroke();
    }
  }
  ctx.fillStyle = ink;
  const axis = rows.length * ROW + 10;
  for (const t of [0, 0.5, 1]) {
    ctx.textAlign = t === 0 ? "left" : t === 1 ? "right" : "center";
    ctx.fillText(pct(t), LABEL + plot * t, axis);
  }
  ctx.textAlign = "left";
}
