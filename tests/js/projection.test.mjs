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
