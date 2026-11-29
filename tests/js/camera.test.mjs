import test from "node:test";
import assert from "node:assert/strict";
import { project } from "../../src/synthax/server/static/js/projection.js";
import {
  dampStep, wrapAngle, followTarget, makeFollow, followStep, chaseCamera, birdCamera, LOOK_TURN, SNAP, CHASE,
} from "../../src/synthax/server/static/js/camera.js";

test("critically damped steps approach the target without overshoot", () => {
  let x = 0, v = 0;
  const seen = [];
  for (let i = 0; i < 120; i++) {
    [x, v] = dampStep(x, v, 1, 5, 1 / 60);
    seen.push(x);
  }
  assert.ok(seen.every((s, i) => s <= 1 && (i === 0 || s >= seen[i - 1])));
  assert.ok(1 - x < 0.01, `settled at ${x}`);
});

test("the step is exact: one big step equals many small ones", () => {
  let a = [0, 0];
  for (let i = 0; i < 100; i++) a = dampStep(a[0], a[1], 2, 4, 0.01);
  const b = dampStep(0, 0, 2, 4, 1);
  assert.ok(Math.abs(a[0] - b[0]) < 1e-9 && Math.abs(a[1] - b[1]) < 1e-9);
  const huge = dampStep(0, 0, 2, 4, 1000);
  assert.ok(Math.abs(huge[0] - 2) < 1e-9 && Number.isFinite(huge[1]));
});

test("angles wrap into (-pi, pi]", () => {
  assert.ok(Math.abs(wrapAngle(3 * Math.PI / 2) + Math.PI / 2) < 1e-12);
  assert.ok(Math.abs(wrapAngle(-3 * Math.PI / 2) - Math.PI / 2) < 1e-12);
});

test("the target looks ahead with speed and into the turn", () => {
  const still = followTarget([0, 0, 0], 0, 0), fast = followTarget([0, 0, 0], 1, 0);
  assert.ok(fast.x > still.x && still.x > 0);
  const turning = followTarget([0, 0, 0], 1, 2);
  assert.ok(Math.abs(turning.yaw - 2 * LOOK_TURN) < 1e-12);
  assert.ok(followTarget([0, 0, 0], 1, -2).yaw < 0);
});

test("the follow starts on the target, snaps on a reset and smooths otherwise", () => {
  const ego = { pose: [0, -4, Math.PI / 2], speed: 0, yaw_rate: 0 };
  let s = followStep(makeFollow(), ego, 1 / 30);
  const t = followTarget(ego.pose, 0, 0);
  assert.ok(s.ready && Math.abs(s.x - t.x) < 1e-12 && Math.abs(s.y - t.y) < 1e-12);
  const moved = { ...ego, pose: [0, -3.5, Math.PI / 2] };
  s = followStep(s, moved, 1 / 30);
  assert.ok(s.y > t.y && s.y < followTarget(moved.pose, 0, 0).y, "lags behind a small move");
  const reset = { ...ego, pose: [0, -3.5 + SNAP + 1, Math.PI / 2] };
  assert.ok(Math.abs(followStep(s, reset, 1 / 30).y - followTarget(reset.pose, 0, 0).y) < 1e-12);
});

test("the yaw follows the short way across the back of the circle", () => {
  let s = followStep(makeFollow(), { pose: [0, 0, Math.PI - 0.05], speed: 0, yaw_rate: 0 }, 1 / 30);
  const ego = { pose: [0, 0, -Math.PI + 0.05], speed: 0, yaw_rate: 0 };
  for (let i = 0; i < 90; i++) {
    s = followStep(s, ego, 1 / 30);
    assert.ok(Math.abs(Math.abs(s.yaw) - Math.PI) < 0.06, `went the long way: ${s.yaw}`);
  }
  assert.ok(Math.abs(wrapAngle(s.yaw - ego.pose[2])) < 1e-3);
});

test("the chase camera sits behind the ego and sees it below centre; bird's-eye looks down", () => {
  const follow = { x: 0, y: 0, yaw: Math.PI / 2 };
  const cam = chaseCamera(follow, 640, 360);
  assert.ok(Math.abs(cam.y + CHASE.back) < 1e-12 && cam.yaw === Math.PI / 2);
  const ego = project(cam, [0, -0.3, 0]);
  assert.ok(ego && Math.abs(ego[0] - 320) < 1e-6 && ego[1] > 180);
  const bird = birdCamera(follow, 640, 360);
  const ahead = project(bird, [0, 1, 0]);
  assert.ok(ahead[1] < 180, "ahead of the ego is up the screen");
  assert.ok(Math.abs(project(bird, [0, 0, 0])[1] - 180) < 1e-6);
});
