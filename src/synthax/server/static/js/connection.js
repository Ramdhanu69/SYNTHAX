// The header's word on the live stream. The browser reconnects a dropped stream by itself, so a
// failure is shown only once the stream has been failing for LOST_AFTER, in plain words. Pure;
// shell.js does the DOM and app.js reports the stream's state with synthax:stream events.

export const LOST_AFTER = 4000; // ms of failing before the header says so
export const LOST_TEXT = "Connection lost, trying again";

// When the stream started failing (ms), or null while it works, after an event at `now`.
export function streamEvent(since, ok, now) {
  return ok ? null : since ?? now;
}

// The header text at `now`: LOST_TEXT once the stream has failed for LOST_AFTER, else null.
export function lostText(since, now) {
  return since !== null && now - since >= LOST_AFTER ? LOST_TEXT : null;
}
