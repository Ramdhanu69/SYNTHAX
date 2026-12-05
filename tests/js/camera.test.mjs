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

const cams = await import("../../src/synthax/server/static/js/camera.js");
const proj = await import("../../src/synthax/server/static/js/projection.js");

test("the cockpit camera sits on the hood, looking along the car", () => {
  const cam = cams.cockpitCamera([1, 2, Math.PI / 2], 1920, 1080);
  assert.ok(Math.abs(cam.x - 1) < 1e-12 && Math.abs(cam.y - (2 + cams.COCKPIT.forward)) < 1e-12);
  assert.equal(cam.z, cams.COCKPIT.height);
  assert.equal(cam.yaw, Math.PI / 2);
  const ahead = proj.project(cam, [1, 6, cams.COCKPIT.height]);
  assert.ok(Math.abs(ahead[0] - 960) < 1e-9 && ahead[1] < 540, "the road ahead is in view, above centre at eye height");
  assert.equal(proj.project(cam, [1, 1.5, 0.05]), null, "the car's own tail is behind the camera");
});

test("free camera: drag turns and tilts within limits, the wheel zooms within limits", () => {
  let f = cams.makeFree(0, 0, 0);
  f = cams.freeRotate(f, 100, 0);
  assert.ok(Math.abs(f.yaw + 100 * cams.FREE.rotate) < 1e-12, "dragging right turns the view");
  f = cams.freeRotate(f, 0, 10000);
  assert.equal(f.pitch, cams.FREE.maxPitch);
  f = cams.freeRotate(f, 0, -10000);
  assert.equal(f.pitch, cams.FREE.minPitch);
  const d0 = f.dist;
  assert.ok(cams.freeZoom(f, 100).dist > d0 && cams.freeZoom(f, -100).dist < d0);
  assert.equal(cams.freeZoom(f, 1e6).dist, cams.FREE.maxDist);
  assert.equal(cams.freeZoom(f, -1e6).dist, cams.FREE.minDist);
});

test("free camera: panning drags the ground with the pointer and stops following", () => {
  const f = { ...cams.makeFree(0, 0, 0.4), pitch: Math.PI / 2 - 1e-9 }; // looking straight down
  const before = cams.freeCamera(f, cams.freeTarget(f, { vehicles: [] }), 800, 600);
  const grabbed = proj.screenToGround(before, 500, 300, cams.FREE.height); // pans are exact at the target height
  const moved = cams.freePan(f, 60, 40, proj.focal(before));
  assert.equal(moved.follow, null);
  const after = cams.freeCamera(moved, [moved.tx, moved.ty], 800, 600);
  const s = proj.project(after, [grabbed[0], grabbed[1], cams.FREE.height]);
  assert.ok(Math.abs(s[0] - 560) < 1e-6 && Math.abs(s[1] - 340) < 1e-6, `the grabbed point follows the pointer: ${s}`);
});

test("free camera: it follows a clicked vehicle, and double-click comes back to the ego", () => {
  const frame = { vehicles: [
    { id: "ego", pose: [0, 0, 0], active: true }, { id: "bot2", pose: [1.5, 0.5, 0], active: true }, { id: "gone", pose: [0.5, 0, 0], active: false },
  ] };
  let f = cams.makeFree(0, 0, 0);
  const cam = cams.freeCamera(f, cams.freeTarget(f, frame), 800, 600);
  const at = proj.project(cam, [1.5, 0.5, 0.05]);
  assert.equal(cams.pickVehicle(cam, frame, at[0] + 5, at[1] - 5), "bot2");
  assert.equal(cams.pickVehicle(cam, frame, 2, 2), null, "nothing near the corner");
  const gone = proj.project(cam, [0.5, 0, 0.05]);
  assert.notEqual(cams.pickVehicle(cam, frame, gone[0], gone[1], 3), "gone");
  f = cams.freeFollow(f, "bot2");
  assert.deepEqual(cams.freeTarget(f, frame), [1.5, 0.5]);
  assert.deepEqual(cams.freeTarget({ ...f, follow: "gone", tx: 9, ty: 9 }, frame), [9, 9], "an inactive vehicle is not followed");
  assert.deepEqual(cams.freeTarget(cams.freeFollow(f, "ego"), frame), [0, 0]);
});

test("mode changes glide critically damped from the old camera to the new", () => {
  const a = proj.makeCamera({ x: 0, y: 0, z: 1, yaw: 3, pitch: 0.2, fov: 1 });
  const b = proj.makeCamera({ x: 4, y: 2, z: 3, yaw: -3, pitch: 1.2, fov: 1.2 });
  const mid = cams.blendCameras(a, b, 0.5);
  assert.ok(Math.abs(mid.x - 2) < 1e-12 && Math.abs(mid.z - 2) < 1e-12 && Math.abs(mid.pitch - 0.7) < 1e-12);
  assert.ok(Math.abs(Math.abs(mid.yaw) - (3 + (2 * Math.PI - 6) / 2)) < 1e-9, "yaw turns the short way, through pi");
  assert.deepEqual(cams.blendCameras(a, b, 1), { ...b, near: Math.min(a.near, b.near) });
  let blend = cams.startBlend(a), last = 0, steps = 0;
  while (blend) {
    assert.ok(blend.s >= last && blend.s <= 1, "never back, never past");
    last = blend.s;
    blend = cams.blendStep(blend, 1 / 60);
    steps++;
  }
  assert.ok(steps > 20 && steps < 90, `glides in ${steps} frames`);
});
