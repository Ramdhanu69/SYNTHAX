// Hash routes of the app (#/home, #/car, #/drone, #/custom) and a registry of screens, so
// later work can add a screen with registerScreen. Unknown routes go home; the browser's
// history gives Back. Pure apart from the window it is started on.
//
// A screen is { enter(), leave() } (both optional); exactly one screen is current.

export const HOME = "home";

// The screen named by a hash such as "#/car", or HOME when it names no registered screen.
export function routeName(hash, names) {
  const m = /^#\/([a-z][a-z0-9-]*)$/.exec(hash || "");
  return m && names.includes(m[1]) ? m[1] : HOME;
}

export function makeRouter() {
  return { screens: new Map(), current: null };
}

export function registerScreen(router, name, screen = {}) {
  if (router.screens.has(name)) throw new Error(`screen ${name} is registered twice`);
  router.screens.set(name, screen);
}

// Make the hash's screen current: leave the old one, enter the new one. Returns its name.
export function showRoute(router, hash) {
  const name = routeName(hash, [...router.screens.keys()]);
  if (name === router.current) return name;
  const old = router.screens.get(router.current);
  if (old && old.leave) old.leave();
  router.current = name;
  const screen = router.screens.get(name);
  if (screen && screen.enter) screen.enter();
  return name;
}

// Follow the window's hash from now on; an unknown hash is replaced (not pushed), so Back
// never returns to it.
export function startRouter(router, win) {
  const sync = () => {
    const want = "#/" + showRoute(router, win.location.hash);
    if (win.location.hash !== want) win.location.replace(want);
  };
  win.addEventListener("hashchange", sync);
  sync();
  return sync;
}
