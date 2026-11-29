// Replays of trace files (synthax.sim.trace: {scene, dt, frames: [{step, poses, events}]})
// in the demo view: event markers for the scrubber, and demo frames rebuilt from poses.
// Pure functions, no DOM.

import { detectObjects, nearestPoint, MAP_TAGS } from "./objects.js";

export const NEAR_MISS = 0.6; // m between car centres (cars are 0.5 m long, 0.24 m wide)
export const REARM = 0.8; // m: a pair must part this far before another near miss counts
export const FAR = 900; // m: despawned vehicles are parked farther out than this

function active(pose) {
  return Math.abs(pose[0]) < FAR && Math.abs(pose[1]) < FAR;
}

// Markers [{ step, index, type, label }] for collisions, near misses and the goal.
export function extractMarkers(trace) {
  const markers = [];
  const close = new Set();
  trace.frames.forEach((f, index) => {
    const ego = f.poses.ego;
    for (const e of f.events) {
      if (e.type === "collision") markers.push({ step: f.step, index, type: "collision", label: `collision with ${e.with}` });
      else if (e.type === "goal") markers.push({ step: f.step, index, type: "goal", label: "goal reached" });
    }
    for (const [id, pose] of Object.entries(f.poses)) {
      if (id === "ego" || !active(pose)) { close.delete(id); continue; }
      const d = Math.hypot(pose[0] - ego[0], pose[1] - ego[1]);
      if (d < NEAR_MISS && !close.has(id)) {
        close.add(id);
        if (!f.events.some((e) => e.type === "collision")) markers.push({ step: f.step, index, type: "near-miss", label: `near miss: ${id} ${d.toFixed(2)} m` });
      } else if (d > REARM) close.delete(id);
    }
  });
  return markers;
}

// Where a frame index sits on the scrubber, 0 to 1.
export function markerFraction(index, count) {
  return count > 1 ? index / (count - 1) : 0;
}

export function stepIndex(index, delta, count) {
  return Math.max(0, Math.min(count - 1, index + delta));
}

export const RATES = [0.25, 0.5, 1, 2, 4];

// Replay playback: { index, count, dt (trace s per frame), playing, rate, acc (s) }.
export function makePlayer(count, dt) {
  return { index: 0, count, dt, playing: true, rate: 1, acc: 0 };
}

// Advance by `seconds` of wall time; stops playing at the last frame.
export function advancePlayer(p, seconds) {
  if (!p.playing) return p;
  let acc = p.acc + seconds * p.rate, index = p.index;
  while (acc >= p.dt && index < p.count - 1) { acc -= p.dt; index++; }
  return { ...p, index, acc: index < p.count - 1 ? acc : 0, playing: index < p.count - 1 };
}

// The keyboard and button commands of viewmode.js applied to a replay.
export function playerCommand(p, command) {
  const rate = (d) => RATES[Math.max(0, Math.min(RATES.length - 1, RATES.indexOf(p.rate) + d))];
  switch (command) {
    case "toggle-play": return { ...p, playing: !p.playing, index: !p.playing && p.index === p.count - 1 ? 0 : p.index, acc: 0 };
    case "step-forward": return { ...p, playing: false, index: stepIndex(p.index, 1, p.count), acc: 0 };
    case "step-back": return { ...p, playing: false, index: stepIndex(p.index, -1, p.count), acc: 0 };
    case "reset": return { ...p, index: 0, acc: 0 };
    case "faster": return { ...p, rate: rate(1) };
    case "slower": return { ...p, rate: rate(-1) };
    default: return p;
  }
}

export function seek(p, index) {
  return { ...p, index: stepIndex(index, 0, p.count), playing: false, acc: 0 };
}

const CAR = [0.25, 0.12], ROBOT = [0.2, 0.15];

function velocity(frames, i, id, dt) {
  const a = frames[Math.max(0, i - 1)].poses[id], b = frames[Math.min(frames.length - 1, i + 1)].poses[id];
  const span = (Math.min(frames.length - 1, i + 1) - Math.max(0, i - 1)) * dt;
  if (!a || !b || !span || !active(a) || !active(b)) return [0, 0, 0];
  const turn = Math.atan2(Math.sin(b[2] - a[2]), Math.cos(b[2] - a[2]));
  return [(b[0] - a[0]) / span, (b[1] - a[1]) / span, turn / span];
}

// Demo frames (the live frame's fields the view reads) from a trace and the scene payload
// it was recorded in. Velocities come from pose differences; there is no driver status.
export function framesFromTrace(trace, scene) {
  const dt = trace.dt, types = new Map((scene.actors || []).map((a) => [a.id, a.type]));
  const egoSize = scene.ego && scene.ego.type === "car" ? CAR : ROBOT;
  const statics = (scene.obstacles || []).filter((o) => !MAP_TAGS.includes(o.tag));
  let success = false, collided = null;
  return trace.frames.map((f, i) => {
    for (const e of f.events) {
      if (e.type === "goal") success = true;
      if (e.type === "collision") collided = e.with;
    }
    const vel = new Map(Object.keys(f.poses).map((id) => [id, velocity(trace.frames, i, id, dt)]));
    const vehicles = Object.entries(f.poses).map(([id, pose]) => ({
      id, kind: id === "ego" ? "ego" : "actor", pose, active: active(pose),
      size: id === "ego" ? egoSize : types.get(id) === "car" ? CAR : ROBOT,
    }));
    const ego = f.poses.ego, [evx, evy, eyr] = vel.get("ego");
    const speed = evx * Math.cos(ego[2]) + evy * Math.sin(ego[2]);
    const others = vehicles
      .filter((v) => v.kind === "actor" && v.active)
      .map((v) => [v.id, types.get(v.id) === "pedestrian" ? "pedestrian" : "car", v.pose[0], v.pose[1], vel.get(v.id)[0], vel.get(v.id)[1]]);
    for (const o of statics) others.push([o.id, "obstacle", ...nearestPoint(o, ego[0], ego[1]), 0, 0]);
    const time = f.step * dt;
    return {
      step: f.step, time, done: i === trace.frames.length - 1, running: false, driver_status: "",
      vehicles, ego: { pose: ego, speed, yaw_rate: eyr },
      objects: detectObjects([ego[0], ego[1], ego[2], evx, evy], others),
      hud: { speed, time, collided_with: collided, success, intent: (scene.overlays && scene.overlays.intent) || null },
    };
  });
}
