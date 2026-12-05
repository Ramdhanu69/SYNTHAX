// Example maps for the editor: editor documents (see synthax/scene/custom.py) that the
// path follower drives from start to goal (tests/test_custom_presets.py runs them). Pure data.

const wall = (x, y, w, h) => ({ kind: "wall", x, y, w, h, yaw: 0 });
const box = (x, y, w, h) => ({ kind: "box", x, y, w, h, yaw: 0 });
const cone = (x, y) => ({ kind: "cone", x, y, w: 0.2, h: 0.2, yaw: 0 });

export const PRESETS = [
  {
    id: "course",
    title: "Obstacle course",
    text: "Weave past boxes and a wall.",
    doc: {
      name: "Obstacle course",
      size: [14, 8],
      obstacles: [box(4, 4.5, 1, 2), box(8, 3, 1, 2), wall(11, 1.5, 0.2, 3), wall(6, 7.2, 3, 0.2), cone(6, 6.5), cone(10, 2.5)],
      start: [1, 4, 0],
      goal: [13, 4],
      route: [[3, 2.5], [5, 2.5], [7, 5.2], [9, 5.2], [11, 4.2]],
      bots: [],
    },
  },
  {
    id: "gap",
    title: "Narrow gap",
    text: "Line up and drive through a 0.6 m gap in a wall.",
    doc: {
      name: "Narrow gap",
      size: [12, 8],
      obstacles: [wall(6, 1.85, 0.3, 3.7), wall(6, 6.15, 0.3, 3.7), box(3, 1, 1, 1), box(9.5, 2, 1.5, 1.5)],
      start: [1, 2.5, 0],
      goal: [11, 6],
      route: [[3, 4], [8, 4]],
      bots: [],
    },
  },
  {
    id: "slalom",
    title: "Slalom",
    text: "Swing left and right around a line of cones.",
    doc: {
      name: "Slalom",
      size: [14, 6],
      obstacles: [cone(3, 3), cone(5, 3), cone(7, 3), cone(9, 3), cone(11, 3)],
      start: [1, 3, 0],
      goal: [13, 3],
      route: [[3, 4], [5, 2], [7, 4], [9, 2], [11, 4]],
      bots: [],
    },
  },
];
