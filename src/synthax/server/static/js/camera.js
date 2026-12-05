// The demo view's camera rig: a critically damped follow of the ego that looks ahead along
// its heading and into turns, and the chase and bird's-eye cameras placed from it. Pure
// functions, no DOM. Distances are at model scale (the car is 0.5 m long).

import { makeCamera, orbitCamera, project } from "./projection.js";

export const OMEGA = 5; // 1/s: follow stiffness (settles in about 1 s, never overshoots)
export const LOOK_AHEAD = 0.3; // m ahead of the ego at rest
export const LOOK_AHEAD_PER_SPEED = 0.5; // s: more ahead the faster it goes
export const LOOK_TURN = 0.5; // s of yaw rate added to the heading: look into turns
export const SNAP = 2.0; // m: a bigger jump (a reset) moves the camera at once
export const CHASE = { back: 1.35, height: 0.62, pitch: 0.36, fov: 1.0 };
export const BIRD = { height: 4.5, fov: 1.0 };

// One exact step of x'' = -2 w x' - w^2 (x - target): stable for any dt.
export function dampStep(x, v, target, omega, dt) {
  const d = x - target, e = Math.exp(-omega * dt), k = v + omega * d;
  return [target + (d + k * dt) * e, (v - omega * k * dt) * e];
}

export function wrapAngle(a) {
  return Math.atan2(Math.sin(a), Math.cos(a));
}

export function followTarget(pose, speed, yawRate) {
  const [x, y, yaw] = pose;
  const ahead = LOOK_AHEAD + LOOK_AHEAD_PER_SPEED * Math.max(0, speed || 0);
  return { x: x + ahead * Math.cos(yaw), y: y + ahead * Math.sin(yaw), yaw: yaw + LOOK_TURN * (yawRate || 0) };
}

export function makeFollow() {
  return { x: 0, y: 0, yaw: 0, vx: 0, vy: 0, vyaw: 0, ready: false };
}

// Advance the follow state by dt seconds toward the ego (frame.ego: pose, speed, yaw_rate).
export function followStep(state, ego, dt, omega = OMEGA) {
  const t = followTarget(ego.pose, ego.speed, ego.yaw_rate);
  if (!state.ready || Math.hypot(t.x - state.x, t.y - state.y) > SNAP) {
    return { x: t.x, y: t.y, yaw: t.yaw, vx: 0, vy: 0, vyaw: 0, ready: true };
  }
  const [x, vx] = dampStep(state.x, state.vx, t.x, omega, dt);
  const [y, vy] = dampStep(state.y, state.vy, t.y, omega, dt);
  // Smooth the yaw on the short way round, then keep it in (-pi, pi].
  const [yaw, vyaw] = dampStep(0, state.vyaw, wrapAngle(t.yaw - state.yaw), omega, dt);
  return { x, y, yaw: wrapAngle(state.yaw + yaw), vx, vy, vyaw, ready: true };
}

// A chase camera behind and above the followed point, looking along its heading.
export function chaseCamera(follow, width, height, rig = CHASE) {
  return makeCamera({
    x: follow.x - rig.back * Math.cos(follow.yaw), y: follow.y - rig.back * Math.sin(follow.yaw), z: rig.height,
    yaw: follow.yaw, pitch: rig.pitch, fov: rig.fov, width, height,
  });
}

// Straight down over the followed point, heading up the screen.
export function birdCamera(follow, width, height, rig = BIRD) {
  return makeCamera({ x: follow.x, y: follow.y, z: rig.height, yaw: follow.yaw, pitch: Math.PI / 2, fov: rig.fov, width, height });
}

// ------------------------------------------------------------------ more cameras
// Cockpit: from the front of the hood (just past the bumper, so the car itself is out of
// view), looking along the car's own heading (no look-ahead smoothing).
export const COCKPIT = { forward: 0.27, height: 0.12, pitch: 0.08, fov: 1.25 };

export function cockpitCamera(pose, width, height, rig = COCKPIT) {
  const [x, y, yaw] = pose;
  return makeCamera({
    x: x + rig.forward * Math.cos(yaw), y: y + rig.forward * Math.sin(yaw), z: rig.height, yaw, pitch: rig.pitch, fov: rig.fov,
    near: 0.02, width, height,
  });
}

// Free: an orbit around a ground target that the viewer drags, zooms and pans; it can follow
// a vehicle (its id) or stay put (follow null).
export const FREE = {
  fov: 1.0, height: 0.05, rotate: 0.006, zoom: 0.0012, minDist: 0.6, maxDist: 15, minPitch: 0.06, maxPitch: 1.5,
};

export function makeFree(x, y, yaw, follow = "ego") {
  return { tx: x, ty: y, dist: 2.4, yaw, pitch: 0.55, follow };
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Drag by (dx, dy) screen pixels: right turns the view, down tilts it up.
export function freeRotate(free, dx, dy, rig = FREE) {
  return { ...free, yaw: wrapAngle(free.yaw - dx * rig.rotate), pitch: clamp(free.pitch + dy * rig.rotate, rig.minPitch, rig.maxPitch) };
}

// A wheel step (deltaY, positive away from the screen) zooms out.
export function freeZoom(free, deltaY, rig = FREE) {
  return { ...free, dist: clamp(free.dist * Math.exp(deltaY * rig.zoom), rig.minDist, rig.maxDist) };
}

// Drag the ground by (dx, dy) screen pixels of a camera with focal length `focalPx`: the
// world moves with the pointer, and the view stops following.
export function freePan(free, dx, dy, focalPx) {
  const k = free.dist / focalPx, c = Math.cos(free.yaw), s = Math.sin(free.yaw);
  return { ...free, tx: free.tx - k * (dx * s - dy * c), ty: free.ty - k * (-dx * c - dy * s), follow: null };
}

export function freeFollow(free, id) {
  return { ...free, follow: id };
}

// The target of a free view in a frame: the followed vehicle while it is active.
export function freeTarget(free, frame) {
  const v = free.follow && frame.vehicles.find((x) => x.id === free.follow && x.active);
  return v ? [v.pose[0], v.pose[1]] : [free.tx, free.ty];
}

export function freeCamera(free, target, width, height, rig = FREE) {
  return orbitCamera([target[0], target[1], rig.height], free.dist, free.yaw, free.pitch, { fov: rig.fov, width, height });
}

// The active vehicle drawn nearest the pixel (sx, sy), within `radius` px of its centre, or null.
export function pickVehicle(cam, frame, sx, sy, radius = 40) {
  let best = null, bestD = radius;
  for (const v of frame.vehicles) {
    if (!v.active) continue;
    const p = project(cam, [v.pose[0], v.pose[1], 0.05]);
    const d = p ? Math.hypot(p[0] - sx, p[1] - sy) : Infinity;
    if (d <= bestD) { best = v.id; bestD = d; }
  }
  return best;
}

// Mode changes glide: s goes 0 to 1 critically damped (no overshoot), and the camera is the
// old one moved toward the new one by s (yaw the short way round).
export const BLEND_OMEGA = 7; // 1/s: about 0.7 s
export const BLEND_DONE = 0.995;

export function startBlend(from) {
  return { from, s: 0, v: 0 };
}

export function blendStep(blend, dt, omega = BLEND_OMEGA) {
  const [s, v] = dampStep(blend.s, blend.v, 1, omega, dt);
  return s >= BLEND_DONE ? null : { ...blend, s, v };
}

export function blendCameras(a, b, s) {
  const mix = (p, q) => p + (q - p) * s;
  return makeCamera({
    ...b, x: mix(a.x, b.x), y: mix(a.y, b.y), z: mix(a.z, b.z), fov: mix(a.fov, b.fov), pitch: mix(a.pitch, b.pitch),
    near: Math.min(a.near, b.near), yaw: wrapAngle(a.yaw + wrapAngle(b.yaw - a.yaw) * s),
  });
}
