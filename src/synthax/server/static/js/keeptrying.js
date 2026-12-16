// Keep trying: when an attempt ends (arrived, crashed or ran out of time) the end banner stays for a
// moment, then the next attempt starts by itself on the next seed, so a learner is seen failing,
// retrying and getting better. Pure: frames go in, and the loop's state, an optional restart and a
// wait come out. tryingview.js does the DOM and the timer.
//
// Stopping: the person's Pause or Space (halt) keeps the loop from restarting until the session runs
// again. Restart (the step count goes back) starts the loop over: attempt 1, an empty tally.

export const RESTART_DELAY = 1500; // ms the end banner stays before the next attempt
export const MAX_SEED = 2 ** 31 - 1;

// The Car screen's default: on for a learner (a trained model or a blank bot); off for the expert and
// the other drivers. The Drone screen starts it on for every pilot.
export function defaultOn(driver) {
  return driver === "blank" || (typeof driver === "string" && driver.startsWith("model:"));
}

// How a finished attempt ended: "success", "collision" or "timeout"; null while it goes on.
export function outcomeOf(frame) {
  if (!frame || !frame.done) return null;
  const h = frame.hud || {};
  return h.collided_with ? "collision" : h.success ? "success" : "timeout";
}

export function nextSeed(seed) {
  return Number.isInteger(seed) && seed >= 0 && seed < MAX_SEED ? seed + 1 : 0;
}

export function newLoop(on) {
  return { on, halted: false, pending: false, attempt: 1, step: 0, endedAt: null, tally: { success: 0, collision: 0, timeout: 0 } };
}

export const setOn = (loop, on) => ({ ...loop, on });
export const halt = (loop) => ({ ...loop, halted: true });
// The next attempt could not be started: stop, so the person sees the error.
export const failed = (loop) => ({ ...loop, halted: true, pending: false });

// Whether the loop will start the next attempt by itself (for the words after an attempt ends).
export const trying = (loop) => loop.on && !loop.halted;

// One frame (or a timer's look at the latest one) at `now` ms: { loop, action, wait }. `action` is
// null or { type: "restart", seed }; `wait` is null or the ms until the loop should look again.
// `delay` is how long the end banner stays.
export function observe(loop, frame, now, delay = RESTART_DELAY) {
  const idle = (l) => ({ loop: l, action: null, wait: null });
  if (!frame) return idle(loop);
  if (loop.pending) {
    // The next attempt was asked for; frames of the one that ended may still be on their way.
    return idle(frame.done ? loop : { ...loop, pending: false, endedAt: null, step: frame.step });
  }
  let l = frame.step < loop.step ? newLoop(loop.on) : loop; // Restart, or a new scenario: start over
  l = { ...l, step: frame.step, halted: frame.running ? false : l.halted };
  if (!frame.done) return idle({ ...l, endedAt: null });
  if (!l.on) return idle(l);
  if (l.endedAt === null) {
    const outcome = outcomeOf(frame);
    l = { ...l, endedAt: now, tally: { ...l.tally, [outcome]: l.tally[outcome] + 1 } };
  }
  if (l.halted) return idle(l);
  const left = delay - (now - l.endedAt);
  if (left > 0) return { loop: l, action: null, wait: left };
  return { loop: { ...l, pending: true, attempt: l.attempt + 1, endedAt: null }, action: { type: "restart", seed: nextSeed(frame.seed) }, wait: null };
}

// What the HUD and the console say while the switch is on: { attempt, tally }, else null.
export function triesText(loop) {
  if (!loop.on) return null;
  const t = loop.tally;
  return { attempt: `Attempt ${loop.attempt}`, tally: `${t.success} arrived · ${t.collision} crashed · ${t.timeout} timed out` };
}
