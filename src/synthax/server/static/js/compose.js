// One demo-view picture from a scene payload and a frame: the draw list through a camera,
// and the drawing of a set of viewports. No DOM: it needs only a 2D context.

import { sortItems, sceneItems } from "./drawlist.js";
import { overlayItems } from "./overlays.js";
import { vehicleItems } from "./vehicles.js";
import { figureItems } from "./figures.js";
import { annotationItems } from "./annotations.js";
import { renderView } from "./renderer.js";
import { horizonY } from "./projection.js";
import { chaseCamera, birdCamera } from "./camera.js";
import { drawHud } from "./hud.js";

export function egoOf(frame) {
  return frame.vehicles.find((v) => v.kind === "ego");
}

export function buildItems(cam, scene, frame, theme, tier, px = 1) {
  const ego = egoOf(frame);
  const cars = tier.shadows ? theme.cars : { ego: { ...theme.cars.ego, shadow: null }, actor: { ...theme.cars.actor, shadow: null } };
  return sortItems([
    ...sceneItems(cam, scene, theme.scene),
    ...overlayItems(cam, scene.overlays, ego.pose, theme.overlay),
    ...vehicleItems(cam, frame, cars),
    ...figureItems(cam, frame, scene, theme.figures, tier.sides),
    ...annotationItems(cam, frame, scene, theme, px),
  ]);
}

export function cameraFor(kind, follow, width, height) {
  return kind === "bird" ? birdCamera(follow, width, height) : chaseCamera(follow, width, height);
}

// Draw each viewport ({ x, y, width, height, camera: "chase" | "bird", hud }) in pixels of
// the context; `scale` turns CSS pixels into backing pixels for the HUD and the labels.
export function drawDemo(ctx, scene, frame, follow, viewports, theme, tier, scale = 1) {
  for (const vp of viewports) {
    const cam = cameraFor(vp.camera, follow, vp.width, vp.height);
    const items = buildItems(cam, scene, frame, theme, tier, scale);
    renderView(ctx, { ...vp, horizon: horizonY(cam), sky: theme.sky, ground: theme.horizonGround }, items, tier);
    if (vp.hud) {
      ctx.save();
      ctx.translate(vp.x, vp.y);
      ctx.scale(scale, scale);
      drawHud(ctx, frame, vp.width / scale, vp.height / scale, theme.hud);
      ctx.restore();
    }
  }
}
