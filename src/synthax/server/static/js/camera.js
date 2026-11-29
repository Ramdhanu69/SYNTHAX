// The demo view's camera rig: a critically damped follow of the ego that looks ahead along
// its heading and into turns, and the chase and bird's-eye cameras placed from it. Pure
// functions, no DOM. Distances are at model scale (the car is 0.5 m long).

import { makeCamera } from "./projection.js";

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
