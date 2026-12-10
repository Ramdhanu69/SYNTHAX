// The model panel's logic: badges, labels, driver names and upload checks. Pure.

export const MAX_UPLOAD = 20 * 1024 * 1024; // bytes, the server's cap
export const MODEL_PREFIX = "model:";

// The compatibility badge of a model entry from GET /api/models.
export function badge(model) {
  if (model.error) return { text: "invalid", kind: "bad", title: model.error };
  if (model.compatible === true) return { text: "fits", kind: "ok", title: "fits this scene" };
  if (model.compatible === false) return { text: "does not fit", kind: "bad", title: model.reason || "" };
  return { text: "unknown", kind: "unknown", title: "" };
}

// A goal model's manifest name is "goal <run>", and runs are often called "goal_...": say it once.
export function cleanName(name) {
  return name.replace(/^(\w+) (\1[_-])/, "$2");
}

export function modelLabel(model) {
  const name = cleanName(model.name || model.id);
  if (model.kind === "npz" && model.layers) return `${name} (${model.activation} ${model.layers.join("-")})`;
  return model.kind === "builtin" ? `${name} (built-in)` : name;
}

export function driverName(id) {
  return MODEL_PREFIX + id;
}

// The model id of a driver name, or null for drivers that are not models.
export function modelOfDriver(name) {
  return typeof name === "string" && name.startsWith(MODEL_PREFIX) ? name.slice(MODEL_PREFIX.length) : null;
}

// Why a chosen file cannot be uploaded, or null when it can.
export function uploadProblem(name, size, max = MAX_UPLOAD) {
  if (!/\.npz$/i.test(name)) return "choose a .npz model file (export SB3 models with scripts/export_model.py)";
  if (!/^[A-Za-z0-9 ._()-]{1,200}\.npz$/i.test(name)) return "rename the file: letters, digits, spaces and . _ ( ) - only";
  if (size > max) return `the file is ${(size / 1048576).toFixed(1)} MB; at most ${(max / 1048576).toFixed(0)} MB`;
  if (size === 0) return "the file is empty";
  return null;
}

export function uploadUrl(name) {
  return "/api/models/upload?filename=" + encodeURIComponent(name);
}

// Models that can drive the chosen scene: fitting ones, then those not known to misfit.
export function drivable(models) {
  return models.filter((m) => !m.error && m.compatible !== false);
}

// The compare view's A and B selects: the drivable models, and each side's pick (a journey's
// milestone, which the list may not hold) added if missing and worded as `labels` say.
// `selected` is the pick or null.
export function compareOptions(models, picks = {}, labels = {}) {
  const out = {};
  for (const side of ["a", "b"]) {
    const options = drivable(models).map((m) => ({ value: m.id, text: modelLabel(m) }));
    const pick = picks[side] ?? null;
    if (pick !== null) {
      const known = options.find((o) => o.value === pick);
      if (known) known.text = labels[side] || known.text;
      else options.push({ value: pick, text: labels[side] || pick });
    }
    out[side] = { options, selected: pick };
  }
  return out;
}
