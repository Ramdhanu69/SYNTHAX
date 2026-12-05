import test from "node:test";
import assert from "node:assert/strict";
import {
  makeCamera, project, horizonY, toCamera, clipPolygonNear, clipSegmentNear, projectPolygon, projectSegment, focal, scaleAt,
} from "../../src/synthax/server/static/js/projection.js";

const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

test("a point straight ahead on the optical axis lands at the screen centre", () => {
  const cam = makeCamera({ x: 0, y: 0, z: 1, yaw: 0, pitch: Math.PI / 4, width: 800, height: 400 });
  const s = project(cam, [1, 0, 0]); // 45 degrees down from a 1 m height
  near(s[0], 400); near(s[1], 200); near(s[2], Math.SQRT2);
});

test("left in the world is left on screen, and yaw turns the view", () => {
  const cam = makeCamera({ yaw: 0, pitch: 0.3 });
  assert.ok(project(cam, [3, 1, 0])[0] < cam.width / 2);
  assert.ok(project(cam, [3, -1, 0])[0] > cam.width / 2);
  const north = makeCamera({ yaw: Math.PI / 2, pitch: 0.3 });
  const a = project(cam, [3, 0.5, 0]), b = project(north, [-0.5, 3, 0]);
  near(a[0], b[0], 1e-6); near(a[1], b[1], 1e-6);
});

test("far ground points approach the horizon from below", () => {
  const cam = makeCamera({ pitch: 0.25, height: 360 });
  const h = horizonY(cam);
  let last = Infinity;
  for (const d of [1, 5, 50, 5000]) {
    const y = project(cam, [d, 0, 0])[1];
    assert.ok(y > h && y < last);
    last = y;
  }
  near(project(cam, [1e7, 0, 0])[1], h, 1e-3);
  near(horizonY(makeCamera({ pitch: 0, height: 360 })), 180);
});

test("the field of view sets the focal length and the screen edge", () => {
  const cam = makeCamera({ fov: Math.PI / 2, height: 400, pitch: 0, z: 0 });
  near(focal(cam), 200);
  near(project(cam, [1, 0, 1])[1], 0); // 45 degrees up is the top edge
  near(scaleAt(cam, 2), 100);
});

test("points behind the near plane are not projected", () => {
  const cam = makeCamera({ pitch: 0, z: 1, near: 0.1 });
  assert.equal(project(cam, [-1, 0, 0]), null);
  assert.equal(project(cam, [0.05, 0, 1]), null);
  assert.ok(project(cam, [0.2, 0, 1]));
});

test("near clipping cuts polygons and segments at the plane", () => {
  const q = [[0, 0, -1], [1, 0, 1], [0, 1, 3]];
  const clipped = clipPolygonNear(q, 0.5);
  assert.ok(clipped.every((p) => p[2] >= 0.5 - 1e-12));
  assert.equal(clipped.length, 4);
  assert.deepEqual(clipPolygonNear([[0, 0, -1], [1, 0, -2], [0, 1, -3]], 0.1), []);
  const seg = clipSegmentNear([0, 0, -1], [0, 0, 3], 1);
  near(seg[0][2], 1); near(seg[1][2], 3);
  assert.equal(clipSegmentNear([0, 0, -1], [0, 0, 0], 1), null);
});

test("a ground square under and ahead of the camera is clipped, not dropped", () => {
  const cam = makeCamera({ x: 0, y: 0, z: 0.5, pitch: 0.2 });
  const poly = projectPolygon(cam, [[-2, -1, 0], [3, -1, 0], [3, 1, 0], [-2, 1, 0]]);
  assert.ok(poly && poly.pts.length >= 4 && poly.depth > cam.near);
  assert.equal(projectPolygon(cam, [[-3, -1, 0], [-2, -1, 0], [-2, 1, 0]]), null);
  const seg = projectSegment(cam, [-2, 0, 0], [3, 0, 0]);
  assert.ok(seg && seg.pts.length === 2);
  const at = toCamera(cam, [cam.x, cam.y, cam.z]);
  assert.ok(at.every((v) => v === 0));
});

test("any camera: looking straight down, a point below lands at the centre and yaw is screen up", async () => {
  const { lookAt, project } = await import("../../src/synthax/server/static/js/projection.js");
  const cam = lookAt([2, 3, 5], [2, 3, 0], { yaw: Math.PI / 2, width: 200, height: 100 });
  assert.ok(Math.abs(cam.pitch - Math.PI / 2) < 1e-12);
  const below = project(cam, [2, 3, 0]);
  assert.ok(Math.abs(below[0] - 100) < 1e-9 && Math.abs(below[1] - 50) < 1e-9 && Math.abs(below[2] - 5) < 1e-9);
  const ahead = project(cam, [2, 4, 0]), right = project(cam, [3, 3, 0]);
  assert.ok(ahead[1] < 50 && Math.abs(ahead[0] - 100) < 1e-9, "+y (the yaw) is up the screen");
  assert.ok(right[0] > 100 && Math.abs(right[1] - 50) < 1e-9, "+x is right when facing +y");
});

test("any camera: looking along the ground puts the horizon mid-screen", async () => {
  const { lookAt, project, horizonY } = await import("../../src/synthax/server/static/js/projection.js");
  const cam = lookAt([0, 0, 1], [10, 10, 1], { width: 300, height: 200, fov: 1.2 });
  assert.ok(Math.abs(cam.pitch) < 1e-12 && Math.abs(cam.yaw - Math.PI / 4) < 1e-12);
  assert.equal(horizonY(cam), 100);
  const level = project(cam, [50, 50, 1]);
  assert.ok(Math.abs(level[1] - 100) < 1e-9 && Math.abs(level[0] - 150) < 1e-9);
  const up = lookAt([0, 0, 0], [1, 0, 1]);
  assert.ok(Math.abs(up.pitch + Math.PI / 4) < 1e-12, "looking up is a negative pitch");
  assert.ok(project(up, [1, 0, 1])[1] - up.height / 2 < 1e-9);
});

test("any camera: points and faces behind the near plane are dropped or cut", async () => {
  const { orbitCamera, project, projectPolygon, projectSegment } = await import("../../src/synthax/server/static/js/projection.js");
  const cam = orbitCamera([0, 0, 0], 4, 0.7, 0.5, { near: 0.05 });
  assert.ok(Math.abs(Math.hypot(cam.x, cam.y, cam.z) - 4) < 1e-12);
  const centre = project(cam, [0, 0, 0]);
  assert.ok(Math.abs(centre[0] - cam.width / 2) < 1e-9 && Math.abs(centre[1] - cam.height / 2) < 1e-9);
  const behind = [cam.x - Math.cos(0.7), cam.y - Math.sin(0.7), cam.z];
  assert.equal(project(cam, behind), null);
  const seg = projectSegment(cam, behind, [0, 0, 0]);
  assert.ok(seg && seg.depth > 0, "a segment crossing the plane is cut, not dropped");
  assert.equal(projectPolygon(cam, [behind, [behind[0] + 0.1, behind[1], behind[2]], [behind[0], behind[1] + 0.1, behind[2]]]), null);
});

test("screen pixels map back to the ground point they show", async () => {
  const { orbitCamera, project, screenToGround, makeCamera } = await import("../../src/synthax/server/static/js/projection.js");
  for (const cam of [orbitCamera([1, -2, 0], 3, 2.1, 0.6), makeCamera({ x: 0, y: 0, z: 4, pitch: Math.PI / 2, yaw: 0.3 })]) {
    for (const p of [[1, -2], [1.5, -1.2], [0.4, -2.6]]) {
      const s = project(cam, [p[0], p[1], 0]);
      if (!s) continue;
      const g = screenToGround(cam, s[0], s[1]);
      assert.ok(Math.hypot(g[0] - p[0], g[1] - p[1]) < 1e-9, `${p} -> ${g}`);
    }
  }
  const level = makeCamera({ z: 1, pitch: 0 });
  assert.equal(screenToGround(level, level.width / 2, 10), null, "above the horizon");
});
