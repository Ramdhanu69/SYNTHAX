// "Train a bot": how long to train, the request for POST /api/train/start, and the training
// panel's words, times and learning curve. Pure; trainview.js does the DOM.

import { contrastRatio } from "./theme.js";

// Steps per second measured for the goal-only learner on this laptop (docs/CONTEXT.md, smoke
// runs with 4 environments): Narrow gap about 1,440, the empty junction about 1,575; busier
// junction stages run 2 to 3 times slower. The durations below are estimates from it.
export const MEASURED_SPEED = 1440;
export const DURATIONS = [
  { id: "quick", title: "Quick try", text: "About 10 minutes", steps: 800_000 },
  { id: "proper", title: "Proper", text: "About 40 minutes", steps: 3_500_000 },
  { id: "long", title: "Long", text: "A few hours", steps: 15_000_000 },
];

// Minutes a number of steps takes at the measured speed.
export function estimateMinutes(steps, speed = MEASURED_SPEED) {
  return steps / speed / 60;
}

// The POST /api/train/start body: target { map: "<saved file>" } or { junction: true }.
export function trainRequest(target, durationId) {
  const d = DURATIONS.find((x) => x.id === durationId) || DURATIONS[0];
  return target.map ? { map: target.map, total_timesteps: d.steps } : { junction: true, total_timesteps: d.steps };
}

// "45 s", "12 min", "1 h 05 min"; "-" when unknown.
export function formatDuration(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "-";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

export function formatSteps(n) {
  return Math.round(n).toLocaleString("en-GB");
}

export function formatSpeed(stepsPerSecond) {
  return stepsPerSecond ? `${formatSteps(stepsPerSecond)} steps a second` : "measuring";
}

export function pctText(rate) {
  return rate === null || rate === undefined ? "-" : `${Math.round(rate * 100)}%`;
}

// The plain-words line about where the run is (GET /api/train/progress).
export function stageLine(p) {
  if (!p || !p.run) return "No training yet. Draw a map and press Train a bot, or open the junction.";
  if (!p.series || !p.series.length) return p.running ? "Starting up: the first results come after a few thousand steps." : "No results were written.";
  const where = p.stage_number ? `Stage ${p.stage_number} of ${p.stage_count}: ` : "";
  const rate = p.stage_success === null || p.stage_success === undefined ? "" :
    ` · ${pctText(p.stage_success)} of its recent tries at this stage reach the goal`;
  return where + p.stage_text + rate;
}

// The driver "Watch it now" gives the session, from GET /api/train/milestones: the run's newest model,
// followed as it trains (the server loads it again at every attempt), else its last milestone; null
// when the run has saved nothing yet.
export function watchDriver(m) {
  if (m.latest) return "model:run:" + m.run;
  return m.milestones.length ? "model:" + m.milestones[m.milestones.length - 1].model : null;
}

// The run's state in a few words (GET /api/train/status).
export function runState(status) {
  if (!status || !status.run) return "";
  if (status.running) return status.stopping ? "Stopping: saving what it has learned" : `Training on ${status.map_name}`;
  return status.returncode === 0 ? "Finished" : `Ended with an error (code ${status.returncode}); see the log in the run folder`;
}

// Colour-blind-safe curve colours (Okabe and Ito's sky blue and orange) on the panel background.
export const CURVE = { bg: "#0f131b", grid: "#2c3341", text: "#a3acbd", line: "#56b4e9", marker: "#e69f00" };

// Contrast of each curve colour against the background: text needs 4.5, lines 3.
export function curveContrast(c = CURVE) {
  return { text: contrastRatio(c.text, c.bg), line: contrastRatio(c.line, c.bg), marker: contrastRatio(c.marker, c.bg) };
}

const LABEL_WIDTH = 64; // px a "stage c2" label takes, with a gap
const LABEL_LINE = 14; // px between label rows

// Give each stage marker the first label row where its label clears the one before it, so
// stages promoted close together do not print over each other.
export function stackLabels(markers) {
  const ends = [];
  return markers.map((m) => {
    let row = 0;
    while (ends[row] !== undefined && m.x < ends[row]) row++;
    ends[row] = m.x + LABEL_WIDTH;
    return { ...m, row };
  });
}

// Pixel geometry of the learning curve in a w x h canvas: success (0 to 1) over steps (0 to the
// run's total, or further if it ran over). Points without a success rate are left out.
export function curveGeometry(p, w, h, pad = { left: 44, right: 12, top: 12, bottom: 26 }) {
  const series = (p && p.series) || [];
  const last = series.length ? series[series.length - 1].step : 0;
  const xMax = Math.max(1, (p && p.total_steps) || 0, last);
  const x = (step) => pad.left + (step / xMax) * (w - pad.left - pad.right);
  const y = (rate) => h - pad.bottom - rate * (h - pad.top - pad.bottom);
  return {
    xMax, pad,
    points: series.filter((s) => s.success !== null && s.success !== undefined).map((s) => [x(s.step), y(s.success)]),
    markers: stackLabels(((p && p.stage_changes) || []).slice(1).map((c) => ({ x: x(c.step), label: c.stage }))),
    grid: [0, 0.5, 1].map((r) => ({ y: y(r), label: `${r * 100}%` })),
    x0: pad.left, x1: w - pad.right, yTop: pad.top, yBottom: h - pad.bottom,
  };
}

// Draw the curve: grid lines with labels, dashed stage markers with the new stage's name, the line.
export function drawCurve(ctx, g, w, h, c = CURVE) {
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, w, h);
  ctx.font = "12px system-ui, sans-serif";
  ctx.lineWidth = 1;
  ctx.textBaseline = "middle";
  for (const line of g.grid) {
    ctx.strokeStyle = c.grid;
    ctx.beginPath();
    ctx.moveTo(g.x0, line.y);
    ctx.lineTo(g.x1, line.y);
    ctx.stroke();
    ctx.fillStyle = c.text;
    ctx.textAlign = "right";
    ctx.fillText(line.label, g.x0 - 6, line.y);
  }
  ctx.textAlign = "left";
  ctx.fillText("0 steps", g.x0, g.yBottom + 14);
  ctx.textAlign = "right";
  ctx.fillText(`${formatSteps(g.xMax)} steps`, g.x1, g.yBottom + 14);
  ctx.strokeStyle = c.marker;
  ctx.fillStyle = c.marker;
  ctx.textAlign = "left";
  ctx.setLineDash([5, 4]);
  for (const m of g.markers) {
    ctx.beginPath();
    ctx.moveTo(m.x, g.yTop);
    ctx.lineTo(m.x, g.yBottom);
    ctx.stroke();
    ctx.fillText(`stage ${m.label}`, m.x + 4, g.yTop + 8 + (m.row || 0) * LABEL_LINE);
  }
  ctx.setLineDash([]);
  if (g.points.length) {
    ctx.strokeStyle = c.line;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    g.points.forEach(([px, py], i) => (i ? ctx.lineTo(px, py) : ctx.moveTo(px, py)));
    ctx.stroke();
  }
}
