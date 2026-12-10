// View modes of the demo view and its keyboard shortcuts, as a small state machine. Pure.
//
//   Space        play / pause         ArrowRight  one step forward
//   ArrowLeft    one step back (replays only)
//   ArrowUp      faster               ArrowDown   slower
//   R            reset the episode    V           next view mode (chase, bird's-eye, split)
//   1 2 3 4      camera: chase, cockpit, bird's-eye, free

export const MODES = ["chase", "bird", "split"];
export const CAMERAS = ["chase", "cockpit", "bird", "free"];
export const CAMERA_NAMES = { chase: "Chase", cockpit: "Cockpit", bird: "Bird's-eye", free: "Free" };
export const SPLIT = 0.62; // the chase view's share of the width in split mode

const KEYS = {
  " ": "toggle-play", ArrowRight: "step-forward", ArrowLeft: "step-back", ArrowUp: "faster", ArrowDown: "slower",
  r: "reset", R: "reset", v: "next-view", V: "next-view",
  1: "mode:chase", 2: "mode:cockpit", 3: "mode:bird", 4: "mode:free",
};

// The command of a keydown, or null for keys that are not shortcuts, keys held with Ctrl,
// Alt or Meta, keys typed into a form field (`editable`) and keys pressed inside a dialog.
// Space presses a focused button or link, so there it is not the play/pause shortcut.
export function keyCommand(ev, editable = false) {
  if (editable || ev.ctrlKey || ev.altKey || ev.metaKey) return null;
  const target = ev.target;
  if (target && target.closest && target.closest("dialog")) return null;
  if (ev.key === " " && target && /^(BUTTON|A|SUMMARY)$/.test(target.tagName)) return null;
  return KEYS[ev.key] || null;
}

export function initialView(mode = "chase") {
  return { mode: MODES.includes(mode) || CAMERAS.includes(mode) ? mode : "chase" };
}

// Apply a command: view commands change the state here; the others are passed on as
// `forward` for the session or the replay to carry out.
export function reduce(state, command) {
  if (command === "next-view") return { state: { ...state, mode: MODES[(MODES.indexOf(state.mode) + 1) % MODES.length] }, forward: null };
  if (command && command.startsWith("mode:")) return { state: initialView(command.slice(5)), forward: null };
  return { state, forward: command };
}

// Viewports in pixels for a mode; the chase view (or the only view) carries the HUD.
export function viewports(mode, width, height) {
  if (mode === "bird" || mode === "cockpit" || mode === "free") return [{ x: 0, y: 0, width, height, camera: mode, hud: true }];
  if (mode === "split") {
    const w = Math.round(width * SPLIT);
    return [
      { x: 0, y: 0, width: w, height, camera: "chase", hud: true },
      { x: w, y: 0, width: width - w, height, camera: "bird", hud: false },
    ];
  }
  return [{ x: 0, y: 0, width, height, camera: "chase", hud: true }];
}
