// The replay scrubber bar (#scrub): a play button, a range with event markers and a step
// label. DOM glue for demoview.js and the exported replay page (standalone.js).

import { markerFraction } from "./replay.js";

export function makeScrubber(doc, onSeek, onCommand) {
  const bar = doc.getElementById("scrub"), range = doc.getElementById("scrub-range"), marks = doc.getElementById("scrub-marks");
  const label = doc.getElementById("scrub-step"), play = doc.getElementById("scrub-play"), exit = doc.getElementById("scrub-exit");
  range.addEventListener("input", () => onSeek(Number(range.value)));
  play.addEventListener("click", () => onCommand("toggle-play"));
  if (exit) exit.addEventListener("click", () => onCommand("exit"));
  return {
    open(count, markers) {
      range.max = String(count - 1);
      marks.textContent = "";
      for (const m of markers) {
        const tick = doc.createElement("span");
        tick.className = m.type;
        tick.title = `${m.label} (step ${m.step})`;
        tick.style.left = `${100 * markerFraction(m.index, count)}%`;
        marks.appendChild(tick);
      }
      bar.hidden = false;
    },
    show(player, frame, note) {
      range.value = String(player.index);
      play.textContent = player.playing ? "Pause" : "Play";
      label.textContent = `step ${frame.step} · ${player.rate}x${note}`;
    },
    close() { bar.hidden = true; },
  };
}
