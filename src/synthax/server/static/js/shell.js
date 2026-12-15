// The app shell: the screens behind the hash routes (home, car, drone, custom, train, journey),
// the home tiles and the settings dialog. DOM glue only; routes are router.js, drawings home.js,
// the Drone screen droneview.js, the Custom screen's map editor editorview.js, the training
// screens trainview.js. It tells the other modules which screen
// is showing with a "synthax:screen" window event, and the demo view the quality with
// "synthax:quality".

import { makeRouter, registerScreen, startRouter } from "./router.js";
import { TILES, drawIcon, followOnSpace } from "./home.js";
import { startDrone } from "./droneview.js";
import { startEditor } from "./editorview.js";
import { startTraining } from "./trainview.js";
import { startKeepTrying } from "./tryingview.js";
import { loadQuality, saveQuality } from "./renderer.js";
import { LOST_AFTER, lostText, streamEvent } from "./connection.js";
import {
  DRIVERS, MAX_BOTS, RANGE_SPEEDS, SITUATIONS, botDriverOptions, botRows, chooseSlot, isSlot, slotChoices, SPEED_CHOICES, driverChoice, plainStatus, situationOf, situationRequest, speedIndex, trainedModels, pickerChoices, mapContext, mapWarning,
} from "./carconsole.js";

export const SCREEN_TITLES = { home: "Home", car: "Car bot", drone: "Drone bot", custom: "Custom", train: "Training", journey: "Learning journey" };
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

// Car mode's simple console. It drives the session through the Advanced controls that
// app.js already owns (#driver, #seed, #speed) and its synthax:load / synthax:command events.
function initConsole(doc, win, keep) {
  const $ = (id) => doc.getElementById(id);
  const driverSelect = $("driver"), picker = $("model-pick"), status = $("plain-status");
  const cmd = (command) => win.dispatchEvent(new CustomEvent("synthax:command", { detail: { command } }));
  const st = { models: [], choice: null, driver: null, last: null };

  function card(parent, item, onClick) {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = "card";
    b.dataset.id = item.id;
    b.setAttribute("aria-pressed", "false");
    const title = doc.createElement("strong"), text = doc.createElement("span");
    title.textContent = item.title;
    text.textContent = item.text;
    b.append(title, text);
    b.addEventListener("click", () => onClick(item));
    parent.appendChild(b);
  }

  function press(parent, id) {
    for (const b of parent.children) b.setAttribute("aria-pressed", String(b.dataset.id === id));
  }

  // Choose a driver through #driver, adding its option when the dashboard has not yet.
  function useDriver(name) {
    if (![...driverSelect.options].some((o) => o.value === name)) {
      const opt = doc.createElement("option");
      opt.value = name;
      opt.textContent = name;
      driverSelect.appendChild(opt);
    }
    driverSelect.value = name;
    driverSelect.dispatchEvent(new Event("change"));
  }

  // The map check: a plain warning while the chosen model was trained on another map (it is still allowed).
  function showWarn() {
    const text = $("model-pick-row").hidden ? "" : mapWarning(st.choices || [], picker.value);
    if ($("model-warn").textContent !== text) $("model-warn").textContent = text;
    $("model-warn").hidden = !text;
  }

  function showPicker() {
    const choices = pickerChoices(trainedModels(st.models, mapContext($("scene-select").value)), st.driver);
    st.choices = choices;
    $("model-pick-row").hidden = !choices.length;
    $("model-none").hidden = choices.length > 0;
    picker.textContent = "";
    for (const m of choices) {
      const opt = doc.createElement("option");
      opt.value = m.driver;
      opt.textContent = m.label;
      picker.appendChild(opt);
    }
    if (choices.some((m) => m.driver === st.driver)) picker.value = st.driver;
    else if (choices.some((m) => m.driver === driverSelect.value)) picker.value = driverSelect.value;
    showWarn();
    return choices;
  }

  function chooseDriver(d) {
    st.choice = d.id;
    press($("drivers"), d.id);
    if (d.driver) {
      $("model-pick-row").hidden = $("model-none").hidden = true;
      useDriver(d.driver);
    } else if (showPicker().length) {
      useDriver(picker.value);
    }
  }

  async function refreshModels() {
    try {
      const resp = await win.fetch("/api/models?scene=junction");
      if (resp.ok) st.models = (await resp.json()).models;
    } catch {
      st.models = [];
    }
    if (st.choice === "model") showPicker();
    showBotDrivers();
    showBots();
  }

  // The bots panel: the drivers of the extra junction bots, sent to app.js on every change.
  const bots = [];
  function showBotDrivers() {
    const select = $("bot-driver"), keep = select.value;
    select.textContent = "";
    for (const o of botDriverOptions(st.models)) {
      const opt = doc.createElement("option");
      opt.value = o.driver;
      opt.textContent = o.label;
      select.appendChild(opt);
    }
    if ([...select.options].some((o) => o.value === keep)) select.value = keep;
  }
  function showBots() {
    const list = $("bot-list");
    list.textContent = "";
    botRows(bots).forEach((b, i) => {
      const li = doc.createElement("li"), swatch = doc.createElement("span"), name = doc.createElement("span"), remove = doc.createElement("button");
      swatch.className = "bot-swatch";
      swatch.style.background = b.color;
      name.textContent = `${b.id}: ${b.driver}`;
      if (isSlot(st.models, b.driver)) {
        // A blank bot: give it a trained bot, keep it blank, or train a new one for the junction.
        const pick = doc.createElement("select");
        pick.setAttribute("aria-label", `Driver of ${b.id}`);
        for (const o of slotChoices(st.models)) {
          const opt = doc.createElement("option");
          opt.value = o.driver;
          opt.textContent = o.label;
          pick.appendChild(opt);
        }
        pick.value = b.driver;
        pick.addEventListener("change", () => {
          const out = chooseSlot(bots, i, pick.value);
          if (out.train) {
            pick.value = b.driver;
            win.dispatchEvent(new CustomEvent("synthax:train-open", { detail: { junction: true } }));
            return;
          }
          bots.splice(0, bots.length, ...out.bots);
          changed();
        });
        name.textContent = `${b.id}: `;
        name.appendChild(pick);
      }
      remove.type = "button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", `Remove ${b.id}`);
      remove.addEventListener("click", () => {
        bots.splice(i, 1);
        changed();
      });
      li.append(swatch, name, remove);
      list.appendChild(li);
    });
    $("bot-add").disabled = bots.length >= MAX_BOTS;
  }
  function changed() {
    showBots();
    win.dispatchEvent(new CustomEvent("synthax:bots", { detail: [...bots] }));
  }
  $("bot-add").addEventListener("click", () => {
    if (bots.length < MAX_BOTS && $("bot-driver").value) {
      bots.push($("bot-driver").value);
      changed();
    }
  });
  showBotDrivers();
  showBots();

  SITUATIONS.forEach((s) => card($("situations"), s, () => {
    press($("situations"), s.id);
    const seed = Number($("seed").value) || 0;
    win.dispatchEvent(new CustomEvent("synthax:load", { detail: situationRequest(s, seed, driverSelect.value) }));
  }));
  DRIVERS.forEach((d) => card($("drivers"), d, chooseDriver));
  picker.addEventListener("change", () => { useDriver(picker.value); showWarn(); });
  $("c-train").addEventListener("click", () => win.dispatchEvent(new CustomEvent("synthax:train-open", { detail: { junction: true } })));
  $("c-play").addEventListener("click", () => cmd("play"));
  $("c-pause").addEventListener("click", () => cmd("pause"));
  $("c-restart").addEventListener("click", () => cmd("reset"));
  const speed = $("c-speed"), slider = $("speed");
  for (const s of SPEED_CHOICES) {
    const opt = doc.createElement("option");
    opt.value = String(s.value);
    opt.textContent = s.label;
    speed.appendChild(opt);
  }
  const syncSpeed = () => {
    const value = String(RANGE_SPEEDS[Number(slider.value)]);
    speed.value = [...speed.options].some((o) => o.value === value) ? value : "";
  };
  speed.addEventListener("change", () => {
    slider.value = String(speedIndex(Number(speed.value)));
    slider.dispatchEvent(new Event("input"));
  });
  slider.addEventListener("input", syncSpeed);
  syncSpeed();
  // The status line; after an attempt ends it also says whether Keep trying starts the next one.
  function showStatus() {
    const text = plainStatus(st.last, keep.retrying());
    if (status.textContent !== text) status.textContent = text;
  }
  win.addEventListener("synthax:tries", showStatus); // the switch or a stop changes what comes next
  win.addEventListener("synthax:frame", (e) => {
    const f = e.detail;
    st.last = f;
    showStatus();
    $("back-editor").hidden = !String(f.scene).startsWith("custom");
    $("c-train").hidden = !$("back-editor").hidden;
    const s = situationOf(f);
    press($("situations"), s ? s.id : null);
    // Follow the session's driver when it changes (a card picked with no model to drive keeps its hint).
    if (f.driver !== st.driver) {
      st.driver = f.driver;
      st.choice = driverChoice(f.driver);
      press($("drivers"), st.choice);
      if (st.choice === "model") showPicker();
      else $("model-pick-row").hidden = $("model-none").hidden = true;
    }
    showWarn();
  });
  win.addEventListener("synthax:scene", refreshModels);
  refreshModels();
  win.dispatchEvent(new Event("synthax:ready")); // app.js sends a frame that came before these listeners again
}

// The live stream's health (app.js): the header says the connection is lost only after it has
// been failing for a while; app.js puts "live" back when the stream opens again.
function initConnection(doc, win) {
  const el = doc.getElementById("status");
  let since = null, timer = 0;
  win.addEventListener("synthax:stream", (e) => {
    since = streamEvent(since, e.detail.ok, Date.now());
    if (since === null) { win.clearTimeout(timer); timer = 0; return; }
    if (!timer) {
      timer = win.setTimeout(() => {
        timer = 0;
        const text = lostText(since, Date.now());
        if (text) { el.textContent = text; el.classList.add("error"); }
      }, LOST_AFTER + 100); // timers may fire a few ms early
    }
  });
}

export function startShell(doc, win) {
  const $ = (id) => doc.getElementById(id);
  const router = makeRouter();

  for (const t of TILES) {
    const tile = $("tile-" + t.id);
    for (const [prop, value] of [["--tile-bg", t.bg], ["--tile-ink", t.ink], ["--tile-text", t.text], ["--tile-accent", t.accent]]) {
      tile.style.setProperty(prop, value);
    }
    drawIcon(tile.querySelector("canvas").getContext("2d"), t.id, ICON_SIZE, t.accent, t.bg);
    followOnSpace(tile);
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
  screen("drone", startDrone(doc, win));
  screen("custom", startEditor(doc, win));
  const training = startTraining(doc, win);
  screen("train", training.train);
  screen("journey", training.journey);
  initSettings(doc, win);
  initConsole(doc, win, startKeepTrying(doc, win)); // Keep trying listens to each frame first
  initConnection(doc, win);
  startRouter(router, win);
  return router;
}
