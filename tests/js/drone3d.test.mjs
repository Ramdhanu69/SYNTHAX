import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { makeCamera, project } from "../../src/synthax/server/static/js/projection.js";
import { LAYER, elevatedBox, boxFootprint } from "../../src/synthax/server/static/js/drawlist.js";
import { TIERS } from "../../src/synthax/server/static/js/renderer.js";
import { followTarget } from "../../src/synthax/server/static/js/camera.js";
import {
  CAMERA_FLOOR, DRONE_ITEM_CAP, DRONE_LOOK, TRAIL_COUNT, TRAIL_POINTS, TUNNEL_ALPHA, boxItems, buildDroneItems, capItems,
  droneCamera, droneFollow, droneItems, floorItems, goalItems, newTrails, pathItems, pullOutOfBoxes, rotate, rotation, trailItems,
  trailStep,
} from "../../src/synthax/server/static/js/drone3d.js";
import { makeFollow } from "../../src/synthax/server/static/js/camera.js";

// Two autopilot flights as the server sends them: a dense obstacle field and a tunnel.
const FRAMES = JSON.parse(readFileSync(new URL("drone_frame.json", import.meta.url), "utf8"));
const W = 1920, H = 1080;
const above = () => makeCamera({ x: 8, y: -6, z: 9, yaw: Math.PI / 2, pitch: 0.8, width: W, height: H });

function followOf(drone) {
  const [x, y] = drone.position;
  return { ...followTarget([x, y, drone.attitude[2]], drone.speed, 0), vx: 0, vy: 0, vyaw: 0, ready: true };
}

function camerasFor(frame) {
  const d = frame.drone, follow = followOf(d);
  const free = { tx: d.position[0], ty: d.position[1], tz: d.position[2], dist: 4, yaw: 0.6, pitch: 0.5 };
  return Object.fromEntries(["chase", "cockpit", "bird", "free"].map((k) => [k, droneCamera(k, d, follow, free, W, H)]));
}

test("the rotation is orthonormal and a pure yaw turns the nose", () => {
  const R = rotation([0.2, -0.3, 1.1]);
  for (let i = 0; i < 3; i++) for (let j = 0; j < 3; j++) {
    const dot = R[0][i] * R[0][j] + R[1][i] * R[1][j] + R[2][i] * R[2][j];
    assert.ok(Math.abs(dot - (i === j ? 1 : 0)) < 1e-12);
  }
  const nose = rotate(rotation([0, 0, Math.PI / 2]), [1, 0, 0]);
  assert.ok(Math.abs(nose[0]) < 1e-12 && Math.abs(nose[1] - 1) < 1e-12);
  const up = rotate(rotation([0, 0.4, 0]), [0, 0, 1]); // positive pitch tips the thrust forward
  assert.ok(up[0] > 0.38);
});

test("the drone has a body, four arms, four spinning discs and a shadow right below", () => {
  const drone = { position: [8, 4, 1.5], attitude: [0, 0, 0] };
  const cam = above();
  const a = droneItems(cam, drone, DRONE_LOOK, 0), b = droneItems(cam, drone, DRONE_LOOK, 0.05);
  const discs = a.filter((it) => it.alpha === 0.35);
  assert.equal(discs.length, 4);
  assert.equal(discs.filter((it) => it.fill === DRONE_LOOK.front).length, 2);
  const blades = (items) => items.filter((it) => it.kind === "line").map((it) => it.pts.flat().join());
  assert.equal(blades(a).length, 4);
  assert.notDeepEqual(blades(a), blades(b));
  const shadows = a.filter((it) => it.layer === LAYER.MARKING);
  assert.equal(shadows.length, 2);
  const below = project(cam, [8, 4, 0]);
  const xs = shadows[1].pts.map((p) => p[0]), ys = shadows[1].pts.map((p) => p[1]);
  assert.ok(Math.min(...xs) < below[0] && below[0] < Math.max(...xs) && Math.min(...ys) < below[1] && below[1] < Math.max(...ys));
  const high = droneItems(cam, { ...drone, position: [8, 4, 3.5] }, DRONE_LOOK).filter((it) => it.layer === LAYER.MARKING);
  assert.ok(high[1].alpha < shadows[1].alpha); // fainter higher up
  assert.ok(a.filter((it) => it.layer === LAYER.SOLID).every((it) => it.depth === a.find((x) => x.layer === LAYER.SOLID).depth));
});

test("floating boxes show their underside from below; tunnel walls are see-through without ticks", () => {
  const fp = boxFootprint(5, 0, 0.5, 0.5);
  const low = makeCamera({ x: 5, y: -3, z: 1, yaw: Math.PI / 2, pitch: -0.2, width: W, height: H });
  const mid = makeCamera({ x: 5, y: -3, z: 2, yaw: Math.PI / 2, pitch: 0, width: W, height: H });
  const flat = (cam) => elevatedBox(cam, fp, 1.5, 2.4, { color: "#808080" }).filter((it) => it.order === 0.5);
  assert.equal(flat(low).length, 1); // the underside, seen from below
  assert.equal(flat(above()).length, 1); // the top, seen from above
  assert.equal(flat(mid).length, 0); // level with the box: sides only
  const cam = makeCamera({ x: 5, y: -3, z: 1.2, yaw: Math.PI / 2, pitch: 0, width: W, height: H });
  const pillar = boxItems(cam, { id: "p", kind: "pillar", center: [5, 0], half: [0.3, 0.3], z0: 0, z1: 3 }, DRONE_LOOK);
  const ticks = pillar.filter((it) => it.kind === "line");
  assert.equal(ticks.length, 5); // 0.5 to 2.5 m on the one face that looks at the camera
  assert.equal(ticks.filter((it) => it.width === 2).length, 2); // 1 m and 2 m
  const wall = boxItems(cam, { id: "t", kind: "tunnel", center: [5, 0], half: [1, 0.15], z0: 0, z1: 2.4 }, DRONE_LOOK);
  assert.ok(wall.length > 0 && wall.every((it) => it.alpha === TUNNEL_ALPHA && it.kind === "poly"));
});

test("floor grid, path ribbon and goal ring", () => {
  const cam = above();
  const floor = floorItems(cam, [16, 8, 3], DRONE_LOOK);
  assert.equal(floor.length, 1 + 15 + 7 + 4);
  const path = [[1, 4, 0.04], [1, 4, 1], [6, 5, 1], [15, 3, 1]];
  const ribbon = pathItems(cam, path, DRONE_LOOK);
  assert.equal(ribbon.length, 3);
  assert.ok(ribbon.every((it) => it.glow === DRONE_LOOK.path && it.layer === LAYER.SOLID && it.width >= 1.5));
  const goal = goalItems(cam, { position: [15, 3, 1], radius: 0.4 }, DRONE_LOOK);
  assert.equal(goal.filter((it) => it.glow === DRONE_LOOK.goal).length, 24);
  assert.ok(goal.some((it) => it.dash) && goal.some((it) => it.fill === DRONE_LOOK.pad));
});

test("each camera sees the drone: chase behind it, cockpit on its nose, top-down and free above", () => {
  for (const frame of Object.values(FRAMES)) {
    const cams = camerasFor(frame), [x, y, z] = frame.drone.position, yaw = frame.drone.attitude[2];
    for (const kind of ["chase", "bird", "free"]) {
      const p = project(cams[kind], [x, y, z]);
      assert.ok(p && p[0] > 0 && p[0] < W && p[1] > 0 && p[1] < H, `${kind} sees the drone`);
    }
    assert.ok(cams.chase.z > z && cams.bird.z > z + 7 && cams.bird.pitch === Math.PI / 2);
    const ahead = (cams.cockpit.x - x) * Math.cos(yaw) + (cams.cockpit.y - y) * Math.sin(yaw);
    assert.ok(Math.abs(ahead - 0.16) < 1e-9 && cams.cockpit.yaw === yaw);
  }
});

const inBox = (p, b) => Math.abs(p[0] - b.center[0]) < b.half[0] && Math.abs(p[1] - b.center[1]) < b.half[1] && p[2] > b.z0 && p[2] < b.z1;

test("a camera is pulled toward the drone until it is outside every box and above the floor", () => {
  const wall = { id: "w", kind: "wall", center: [5, 0], half: [0.15, 2], z0: 0, z1: 3 };
  const free = [4, 0, 1];
  assert.deepEqual(pullOutOfBoxes([2, 0, 1], free, [wall]), [2, 0, 1]); // nothing in the way
  const behind = pullOutOfBoxes([8, 0, 1], free, [wall]); // a wall between the drone and the camera
  assert.ok(behind[0] < 5 - 0.15 && behind[0] > free[0] && !inBox(behind, wall));
  const inside = pullOutOfBoxes([5, 0.5, 1], free, [wall]); // the camera is in the wall
  assert.ok(!inBox(inside, wall) && inside[0] < 5 - 0.15);
  const low = pullOutOfBoxes([0, 0, -1], [2, 0, 1], []); // under the floor
  assert.ok(low[2] >= CAMERA_FLOOR && low[0] > 0 && low[0] < 2);
  const touching = pullOutOfBoxes([8, 0, 1], [4.8, 0, 1], [wall]); // the drone is closer to the wall than the margin
  assert.ok(!inBox(touching, wall) && touching[0] <= 4.85 + 1e-9);
  assert.deepEqual(pullOutOfBoxes([8, 0, 1], [5, 0, 1], [wall]), [8, 0, 1]); // the drone is inside it: left alone
});

test("in a tunnel the chase and cockpit cameras never end inside a wall or a ring, whichever way the drone points", () => {
  const T = (id, y) => ({ id, kind: "tunnel", center: [15, y], half: [1, 0.15], z0: 0, z1: 2.4 });
  const boxes = [
    T("l", 2.9), T("r", 0.4), { id: "ring", kind: "ring", center: [15, 1.8], half: [0.075, 0.62], z0: 1.54, z1: 2.4 },
    { id: "block", kind: "block", center: [17.5, 1.65], half: [0.3, 0.3], z0: 0, z1: 2.4 },
  ];
  let raw = 0;
  for (const position of [[15.2, 1.65, 1.2], [15.2, 2.6, 1.2]]) { // mid-tunnel, and beside the left wall
    for (let k = 0; k < 24; k++) {
      const yaw = (k * 2 * Math.PI) / 24;
      const drone = { position, attitude: [0, 0, yaw] };
      const follow = { ...followOf(drone), yaw };
      for (const kind of ["chase", "cockpit"]) {
        const before = droneCamera(kind, drone, follow, null, W, H);
        const after = droneCamera(kind, drone, follow, null, W, H, boxes);
        raw += boxes.some((b) => inBox([before.x, before.y, before.z], b));
        assert.ok(!boxes.some((b) => inBox([after.x, after.y, after.z], b)), `${kind} at ${position} yaw ${yaw}`);
        assert.ok(after.z >= CAMERA_FLOOR && after.yaw === before.yaw && after.pitch === before.pitch);
      }
    }
  }
  assert.ok(raw > 0, "some of these views started inside a box");
});

test("the chase camera keeps a fast drone in view whichever way it flies, at every playback speed", () => {
  // 7 m/s toward the camera, away, and sideways; a frame of 1/60 s of screen time is 1, 4 or 20 as long in flight.
  for (const [vx, vy] of [[-7, 0], [7, 0], [0, 7]]) {
    for (const speed of [1, 4, 20]) {
      const dt = speed / 60, drone = { position: [8, 4, 1], attitude: [0, 0, 0] };
      let follow = droneFollow(makeFollow(), drone, dt);
      for (let t = dt; t <= 1; t += dt) {
        drone.position = [8 + vx * t, 4 + vy * t, 1];
        follow = droneFollow(follow, drone, dt);
        const p = project(droneCamera("chase", drone, follow, null, W, H), drone.position);
        assert.ok(p && p[0] > 0 && p[0] < W && p[1] > 0 && p[1] < H, `${vx},${vy} at ${speed}x, ${t.toFixed(2)} s: ${p}`);
      }
    }
  }
});

test("the build is sorted, capped, and keeps the nearest items", () => {
  const items = [{ depth: 5 }, { depth: 1 }, { depth: 9 }, { depth: 3 }];
  assert.deepEqual(capItems(items, 2), [{ depth: 1 }, { depth: 3 }]);
  const frame = FRAMES.field;
  const many = { ...frame, boxes: Array.from({ length: 120 }, (_, i) => ({ id: `p${i}`, kind: "pillar", center: [1 + (i % 15), 1 + Math.floor(i / 15) * 0.9], half: [0.2, 0.2], z0: 0, z1: 3 })) };
  const built = buildDroneItems(above(), many, DRONE_LOOK, TIERS.high, 0);
  assert.ok(built.length > 500 && built.length <= DRONE_ITEM_CAP, `${built.length} items`);
});

const flying = (seed, step, extra = {}) => ({
  driver: "model:run:r", scene: "field_easy", stage: "a", seed, step, done: false,
  drone: { position: [2 + step * 0.01, 4, 1] }, hud: {}, ...extra,
});
const fly = (trails, seed, steps, hud = {}) => {
  for (let step = 0; step <= steps; step++) trails = trailStep(trails, flying(seed, step, step === steps ? { done: true, hud } : {}));
  return trails;
};

test("trails: one per finished attempt with how it ended, at most 60 points and the last 40", () => {
  let t = fly(newTrails(), 1, 200, { success: true });
  t = trailStep(t, flying(1, 200, { done: true, hud: { success: true } })); // the end frame again
  t = fly(t, 2, 5, { collided_with: "floor" });
  t = fly(t, 3, 100);
  assert.deepEqual(t.list.map((x) => x.outcome), ["success", "collision", "timeout"]);
  assert.deepEqual(t.list.map((x) => x.points.length), [TRAIL_POINTS, 6, TRAIL_POINTS]);
  assert.deepEqual([t.list[0].points[0], t.list[0].points.at(-1)], [[2, 4, 1], [4, 4, 1]]); // both ends kept
  assert.equal(trailStep(t, flying(2, 5, { done: true })).list.length, 3); // a late frame of an earlier attempt adds nothing
  assert.equal(trailStep(t, { ...flying(4, 0), waiting: true }).list.length, 3);
  for (let seed = 4; seed < 60; seed++) t = fly(t, seed, 2);
  assert.equal(t.list.length, TRAIL_COUNT);
  // The same seed restarted is a new attempt; another phase's world starts with no trails.
  assert.equal(fly(t, 59, 2).points.length, 3);
  assert.equal(trailStep(t, flying(60, 0, { stage: "b" })).list.length, 0);
});

test("trails: green, red with a cross, grey; older ones fade, or not at all with reduced motion", () => {
  const points = Array.from({ length: TRAIL_POINTS }, (_, i) => [6 + i * 0.05, 4, 1]);
  const list = ["success", "collision", "timeout"].map((outcome) => ({ points, outcome }));
  const items = trailItems(above(), list, DRONE_LOOK);
  const of = (outcome) => items.filter((it) => it.stroke === DRONE_LOOK.trail[outcome]);
  assert.equal(of("success").length, 6); // 59 segments in lines of 10
  assert.equal(of("timeout").length, 6);
  assert.equal(of("collision").length, 8); // and the two strokes of the cross
  assert.equal(of("success")[0].pts.length, 11);
  assert.ok(of("success")[0].alpha < of("collision")[0].alpha && of("collision")[0].alpha < of("timeout")[0].alpha);
  const still = trailItems(above(), list, DRONE_LOOK, true);
  assert.equal(new Set(still.map((it) => it.alpha)).size, 1);
  // A full set stays well inside the cap, and the view draws it.
  const full = Array.from({ length: TRAIL_COUNT }, () => ({ points, outcome: "collision" }));
  assert.ok(trailItems(above(), full, DRONE_LOOK).length <= DRONE_ITEM_CAP / 3);
  const bare = buildDroneItems(above(), FRAMES.field, DRONE_LOOK, TIERS.high, 0).length;
  assert.equal(buildDroneItems(above(), FRAMES.field, DRONE_LOOK, TIERS.high, 0, list).length, Math.min(DRONE_ITEM_CAP, bare + items.length));
});

const MEDIAN_MS = 8, BUILDS = 200;
for (const [name, frame] of Object.entries(FRAMES)) {
  for (const [kind, cam] of Object.entries(camerasFor(frame))) {
    test(`the ${kind} draw list of the ${name} frame builds in under ${MEDIAN_MS} ms (median of ${BUILDS}) within the cap`, () => {
      const times = [];
      let count = 0;
      for (let i = 0; i < BUILDS; i++) {
        const t0 = performance.now();
        count = buildDroneItems(cam, frame, DRONE_LOOK, TIERS.high, i / 60).length;
        times.push(performance.now() - t0);
      }
      times.sort((a, b) => a - b);
      assert.ok(times[BUILDS / 2] < MEDIAN_MS, `median ${times[BUILDS / 2].toFixed(2)} ms`);
      assert.ok(count > 20 && count <= DRONE_ITEM_CAP, `${count} items`);
    });
  }
}
