// The episode browser's logic: the failed episodes of a finished evaluation job, filtered
// by model and outcome, and the replay request of one. Pure.

export const FAILURES = ["collision", "timeout", "error"];

// A job can be browsed once it no longer runs (done, cancelled or stopped by an error).
export function browsable(view) {
  return Boolean(view) && view.status !== "running";
}

// Failed episodes in the job's model order, then by seed. `model` and `outcome` are "all"
// or one value.
export function failedEpisodes(view, { model = "all", outcome = "all" } = {}) {
  const out = [];
  for (const m of view.spec.models) {
    if (model !== "all" && m !== model) continue;
    for (const r of view.episodes[m] || []) {
      if (!FAILURES.includes(r.outcome) || (outcome !== "all" && r.outcome !== outcome)) continue;
      out.push({ model: m, seed: r.seed, outcome: r.outcome, steps: r.steps, detail: r.error || r.collided_with || "" });
    }
  }
  return out.sort((x, y) => view.spec.models.indexOf(x.model) - view.spec.models.indexOf(y.model) || x.seed - y.seed);
}

// Failures per model and outcome, for the filter labels.
export function failureCounts(view) {
  const counts = {};
  for (const m of view.spec.models) {
    counts[m] = Object.fromEntries(FAILURES.map((k) => [k, 0]));
    for (const r of view.episodes[m] || []) if (FAILURES.includes(r.outcome)) counts[m][r.outcome] += 1;
  }
  return counts;
}

export function episodeLabel(ep) {
  return `${ep.model} · seed ${ep.seed} · ${ep.outcome}` + (ep.detail ? ` (${ep.detail})` : "") + ` · ${ep.steps} steps`;
}

export function episodeUrl(jobId, model, seed) {
  return `/api/eval/${jobId}/episode?model=${encodeURIComponent(model)}&seed=${seed}`;
}
