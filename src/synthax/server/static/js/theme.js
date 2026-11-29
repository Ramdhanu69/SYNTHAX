// The demo view's dark palette. Every colour of the view comes from here.

export const THEME = {
  sky: "#0b0f17",
  horizonGround: "#141a24",
  scene: {
    ground: "#1a212d", road: "#2a3242", laneLine: "#c9d3e3",
    obstacleTop: "#3b4558", obstacleSide: "#2b3344", wallTop: "#4a5468", wallSide: "#353d4f",
  },
  cars: {
    ego: { body: "#e8edf5", bodySide: "#aab4c4", cabin: "#1f2a3a", cabinSide: "#151d29", light: "#7fd3ff", shadow: "rgba(0,0,0,0.45)" },
    actor: { body: "#8f9bb0", bodySide: "#677388", cabin: "#2b3444", cabinSide: "#202836", shadow: "rgba(0,0,0,0.4)" },
  },
  figures: {
    pedestrian: { body: "#c7a6ff", bodySide: "#9a7ad6", head: "#e3d4ff" },
    pole: { top: "#9aa6ba", side: "#6f7b8f" },
  },
  overlay: { route: "#3fa9ff", stopLine: "#f2f5fa", zone: "#f0c43c", zoneEdge: "#f0c43c" },
  // Risk 0, 1, 2 (low, caution, danger).
  risk: ["#56b4e9", "#f0e442", "#ff8a5c"],
  labelBackground: "rgba(8,11,17,0.82)",
  hud: {
    text: "#eef2f8", muted: "#a9b4c6", accent: "#3fa9ff", track: "#2a3344", panel: "rgba(8,11,17,0.72)",
    danger: "#b3261e", success: "#1f6f43", bannerText: "#ffffff",
  },
};
