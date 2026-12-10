// The home screen's tiles (route, colours) and the canvas drawings of the app's screens:
// tile icons. Pure: it
// draws on a 2D context it is given. Every text colour is checked with theme.contrastRatio.

import { contrastRatio } from "./theme.js";

export const TEXT_CONTRAST = 4.5; // WCAG AA, normal text
export const GRAPHIC_CONTRAST = 3; // WCAG AA, icons and other graphics

// ink: titles, text: descriptions and badges, accent: the icon, on the tile's bg.
export const TILES = [
  { id: "car", route: "#/car", bg: "#15314d", ink: "#ffffff", text: "#cfe0f5", accent: "#7fd3ff" },
  { id: "drone", route: "#/drone", bg: "#2b2250", ink: "#ffffff", text: "#ddd3f7", accent: "#c7a6ff" },
  { id: "custom", route: "#/custom", bg: "#163b30", ink: "#ffffff", text: "#cdeee2", accent: "#7fe0b8" },
];

// [label, foreground, background, required ratio] for every colour pair on the tiles.
export function tilePairs(tiles = TILES) {
  return tiles.flatMap((t) => [
    [`${t.id} title`, t.ink, t.bg, TEXT_CONTRAST],
    [`${t.id} text`, t.text, t.bg, TEXT_CONTRAST],
    [`${t.id} icon`, t.accent, t.bg, GRAPHIC_CONTRAST],
  ]);
}

// The pairs that miss their ratio: [label, ratio], empty when all pass.
// A tile is a link, which only Enter follows; Space follows it too, as it does the buttons beside it.
export function followOnSpace(tile) {
  tile.addEventListener("keydown", (ev) => {
    if (ev.key !== " " || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    ev.preventDefault();
    tile.click();
  });
}

export function contrastFailures(pairs) {
  return pairs.map(([label, fg, bg, min]) => [label, contrastRatio(fg, bg), min]).filter(([, r, min]) => r < min).map(([l, r]) => [l, r]);
}

function circle(ctx, x, y, r) {
  ctx.beginPath();
  ctx.arc(x, y, r, 0, 2 * Math.PI);
}

function lines(ctx, pts) {
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (const [x, y] of pts.slice(1)) ctx.lineTo(x, y);
}

// A tile icon of `kind` ("car", "drone", "custom") in a size x size box at the origin.
export function drawIcon(ctx, kind, size, color, background) {
  const s = size / 100;
  ctx.save();
  ctx.scale(s, s);
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineWidth = 5;
  if (kind === "car") {
    lines(ctx, [[10, 66], [12, 50], [28, 46], [40, 32], [66, 32], [80, 46], [90, 50], [90, 66]]);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = background;
    lines(ctx, [[42, 37], [52, 37], [52, 46], [34, 46]]);
    ctx.closePath();
    ctx.fill();
    lines(ctx, [[57, 37], [64, 37], [73, 46], [57, 46]]);
    ctx.closePath();
    ctx.fill();
    for (const x of [28, 72]) {
      ctx.fillStyle = background;
      circle(ctx, x, 66, 11);
      ctx.fill();
      ctx.fillStyle = color;
      circle(ctx, x, 66, 7);
      ctx.fill();
    }
  } else if (kind === "drone") {
    lines(ctx, [[26, 26], [74, 74]]);
    ctx.stroke();
    lines(ctx, [[74, 26], [26, 74]]);
    ctx.stroke();
    for (const [x, y] of [[24, 24], [76, 24], [24, 76], [76, 76]]) {
      circle(ctx, x, y, 14);
      ctx.stroke();
      circle(ctx, x, y, 4);
      ctx.fill();
    }
    circle(ctx, 50, 50, 12);
    ctx.fill();
  } else if (kind === "custom") {
    ctx.lineWidth = 3;
    for (let i = 20; i <= 80; i += 20) {
      lines(ctx, [[i, 14], [i, 86]]);
      ctx.stroke();
      lines(ctx, [[14, i], [86, i]]);
      ctx.stroke();
    }
    ctx.lineWidth = 7;
    ctx.strokeStyle = background;
    lines(ctx, [[22, 78], [22, 48], [58, 48], [58, 22], [80, 22]]);
    ctx.stroke();
    ctx.lineWidth = 5;
    ctx.strokeStyle = color;
    lines(ctx, [[22, 78], [22, 48], [58, 48], [58, 22], [80, 22]]);
    ctx.stroke();
    circle(ctx, 22, 80, 7);
    ctx.fill();
    lines(ctx, [[80, 30], [80, 8], [94, 13], [80, 18]]);
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

export const PREVIEW = {
  custom: { bg: "#0f1d1a", grid: "#1d3530", block: "#2c4a42", route: "#7fe0b8", car: "#e8edf5", start: "#56b4e9", goal: "#ff7043" }, // the map editor
};
