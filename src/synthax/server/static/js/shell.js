// The app shell: the screens behind the hash routes (home, car, drone, custom), the home
// tiles, the previews on the Drone and Custom screens, and the settings dialog. DOM glue
// only; routes are router.js, drawings home.js. It tells the other modules which screen
// is showing with a "synthax:screen" window event, and the demo view the quality with
// "synthax:quality".

import { makeRouter, registerScreen, startRouter } from "./router.js";
import { PREVIEW, TILES, drawCustomPreview, drawDronePreview, drawIcon } from "./home.js";
import { loadQuality, saveQuality } from "./renderer.js";
import { prefersReducedMotion } from "./theme.js";

export const SCREEN_TITLES = { home: "Home", car: "Car bot", drone: "Drone bot", custom: "Custom" };
const ICON_SIZE = 96; // px, the tile icons' canvases

function initSettings(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const dialog = $("settings"), quality = $("quality"), mode = $("window-mode"), info = $("settings-info");
  const syncMode = () => { mode.value = doc.fullscreenElement ? "fullscreen" : "window"; };
  $("settings-open").addEventListener("click", () => {
    quality.value = loadQuality(win);
    syncMode();
    info.textContent = "";
    dialog.showModal();
  });
  $("settings-close").addEventListener("click", () => dialog.close());
  quality.addEventListener("change", () => {
    info.textContent = saveQuality(win, quality.value) ? "" : "Saved until the app closes (this window cannot store settings).";
    win.dispatchEvent(new CustomEvent("synthax:quality", { detail: quality.value }));
  });
  mode.addEventListener("change", async () => {
    try {
      if (mode.value === "fullscreen") await doc.documentElement.requestFullscreen();
      else if (doc.fullscreenElement) await doc.exitFullscreen();
      info.textContent = "";
    } catch {
      info.textContent = "Full screen is not available in this window.";
      syncMode();
    }
  });
  doc.addEventListener("fullscreenchange", syncMode);
}

export function startShell(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const router = makeRouter();
  let anim = 0;

  for (const t of TILES) {
    const tile = $("tile-" + t.id);
    for (const [prop, value] of [["--tile-bg", t.bg], ["--tile-ink", t.ink], ["--tile-text", t.text], ["--tile-accent", t.accent]]) {
      tile.style.setProperty(prop, value);
    }
    drawIcon(tile.querySelector("canvas").getContext("2d"), t.id, ICON_SIZE, t.accent, t.bg);
  }

  function stopPreview() {
    if (anim) win.cancelAnimationFrame(anim);
    anim = 0;
  }

  // Animate a preview while its screen shows; with reduced motion draw one still frame.
  function preview(canvas, draw, colors) {
    const ctx = canvas.getContext("2d");
    const frame = (now) => {
      draw(ctx, now / 1000, canvas.width, canvas.height, colors);
      anim = prefersReducedMotion(win) ? 0 : win.requestAnimationFrame(frame);
    };
    stopPreview();
    frame(prefersReducedMotion(win) ? 4000 : 0);
  }

  function screen(name, extra = {}) {
    const el = $("screen-" + name);
    registerScreen(router, name, {
      enter() {
        el.hidden = false;
        $("back-home").hidden = name === "home";
        $("screen-name").textContent = name === "home" ? "" : SCREEN_TITLES[name];
        doc.title = name === "home" ? "SYNTHAX" : `${SCREEN_TITLES[name]} · SYNTHAX`;
        if (extra.enter) extra.enter();
        win.dispatchEvent(new CustomEvent("synthax:screen", { detail: name }));
        const heading = el.querySelector("h2");
        if (heading && doc.activeElement !== heading) heading.focus({ preventScroll: true });
      },
      leave() {
        el.hidden = true;
        if (extra.leave) extra.leave();
      },
    });
  }

  screen("home");
  screen("car", { leave: () => win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command: "pause" } })) });
  screen("drone", { enter: () => preview($("drone-preview"), drawDronePreview, PREVIEW.drone), leave: stopPreview });
  screen("custom", { enter: () => preview($("custom-preview"), drawCustomPreview, PREVIEW.custom), leave: stopPreview });
  initSettings(doc, win);
  startRouter(router, win);
  return router;
}
