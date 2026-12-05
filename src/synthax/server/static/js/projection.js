// Camera model and perspective projection for the demo view. Pure functions, no DOM.
//
// World: x, y on the ground, z up (metres). A camera sits at (x, y, z), looks along
// heading `yaw` (radians from +x) tilted down by `pitch` (0 level, pi/2 straight down, below 0 up),
// with a vertical field of view `fov` (radians) onto a `width` x `height` pixel screen.
// Camera space is [right, up, depth]; points with depth below `near` are clipped.

export function makeCamera(opts) {
  return { x: 0, y: 0, z: 1, yaw: 0, pitch: 0.3, fov: 1.0, near: 0.05, width: 640, height: 360, ...opts };
}

export function focal(cam) {
  return cam.height / 2 / Math.tan(cam.fov / 2);
}

export function toCamera(cam, p) {
  const dx = p[0] - cam.x, dy = p[1] - cam.y, dz = (p[2] || 0) - cam.z;
  const c = Math.cos(cam.yaw), s = Math.sin(cam.yaw);
  const fwd = c * dx + s * dy, left = -s * dx + c * dy;
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  return [-left, fwd * sp + dz * cp, fwd * cp - dz * sp];
}

// A camera-space point to [sx, sy, depth]; the caller makes sure depth >= near.
export function cameraToScreen(cam, q) {
  const f = focal(cam);
  return [cam.width / 2 + (f * q[0]) / q[2], cam.height / 2 - (f * q[1]) / q[2], q[2]];
}

export function project(cam, p) {
  const q = toCamera(cam, p);
  return q[2] < cam.near ? null : cameraToScreen(cam, q);
}

// Screen row of the ground's vanishing line (may lie off screen when looking down steeply).
export function horizonY(cam) {
  return cam.height / 2 - focal(cam) * Math.tan(cam.pitch);
}

function lerp(a, b, t) {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

// Sutherland-Hodgman against the plane depth = near, for camera-space polygons.
export function clipPolygonNear(points, near) {
  const out = [];
  for (let i = 0; i < points.length; i++) {
    const a = points[i], b = points[(i + 1) % points.length];
    const ina = a[2] >= near, inb = b[2] >= near;
    if (ina) out.push(a);
    if (ina !== inb) out.push(lerp(a, b, (near - a[2]) / (b[2] - a[2])));
  }
  return out;
}

export function clipSegmentNear(a, b, near) {
  const ina = a[2] >= near, inb = b[2] >= near;
  if (ina && inb) return [a, b];
  if (!ina && !inb) return null;
  const m = lerp(a, b, (near - a[2]) / (b[2] - a[2]));
  return ina ? [a, m] : [m, b];
}

// A world polygon to { pts: screen [x, y] list, depth: mean camera depth }, or null when
// it lies wholly behind the near plane.
export function projectPolygon(cam, world) {
  const clipped = clipPolygonNear(world.map((p) => toCamera(cam, p)), cam.near);
  if (clipped.length < 3) return null;
  const screen = clipped.map((q) => cameraToScreen(cam, q));
  const depth = screen.reduce((sum, s) => sum + s[2], 0) / screen.length;
  return { pts: screen.map((s) => [s[0], s[1]]), depth };
}

export function projectSegment(cam, a, b) {
  const seg = clipSegmentNear(toCamera(cam, a), toCamera(cam, b), cam.near);
  if (!seg) return null;
  const s0 = cameraToScreen(cam, seg[0]), s1 = cameraToScreen(cam, seg[1]);
  return { pts: [[s0[0], s0[1]], [s1[0], s1[1]]], depth: (s0[2] + s1[2]) / 2 };
}

// Pixels per metre at a camera depth: sizes text and markers by distance.
export function scaleAt(cam, depth) {
  return focal(cam) / Math.max(depth, cam.near);
}

// A camera at `from` looking at `target` (both [x, y, z]): yaw and pitch from the two points.
// Straight down keeps `opts.yaw` as the screen's up direction.
export function lookAt(from, target, opts = {}) {
  const dx = target[0] - from[0], dy = target[1] - from[1], dz = (target[2] || 0) - (from[2] || 0);
  const flat = Math.hypot(dx, dy);
  return makeCamera({
    ...opts, x: from[0], y: from[1], z: from[2] || 0,
    yaw: flat > 1e-9 ? Math.atan2(dy, dx) : (opts.yaw ?? 0), pitch: Math.atan2(-dz, flat),
  });
}

// A camera `distance` m from `target`, looking at it along heading `yaw`, tilted down by `pitch`.
export function orbitCamera(target, distance, yaw, pitch, opts = {}) {
  const c = Math.cos(pitch);
  return makeCamera({
    ...opts, x: target[0] - distance * c * Math.cos(yaw), y: target[1] - distance * c * Math.sin(yaw),
    z: (target[2] || 0) + distance * Math.sin(pitch), yaw, pitch,
  });
}

// The point [x, y] at height `z` seen at screen pixel (sx, sy), or null when the pixel's ray
// never reaches that height (above the horizon, or the plane is behind the camera).
export function screenToGround(cam, sx, sy, z = 0) {
  const f = focal(cam), r = (sx - cam.width / 2) / f, u = (cam.height / 2 - sy) / f;
  const c = Math.cos(cam.yaw), s = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
  // World axes of camera space: right (s, -c, 0), up (c sp, s sp, cp), forward (c cp, s cp, -sp).
  const dx = r * s + u * c * sp + c * cp, dy = -r * c + u * s * sp + s * cp, dz = u * cp - sp;
  const t = (z - cam.z) / dz;
  if (!Number.isFinite(t) || t <= 0) return null;
  return [cam.x + dx * t, cam.y + dy * t];
}
