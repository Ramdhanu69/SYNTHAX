import test from "node:test";
import assert from "node:assert/strict";
import {
  FULL, GRID, KINDS, LIMITS, ROTATE_STEP, addObstacle, addWaypoint, deleteSelection, hitTest, inBounds, load, makeEditor,
  moveSelection, newMap, redo, resizeSelection, rotateSelection, select, setGoal, setName, setSize, setStart, sizeNote, snap,
  toDocument, undo,
} from "../../src/synthax/server/static/js/editor.js";

test("limit notes use the real limits, in plain words", () => {
  assert.ok(FULL.obstacles.includes(`${LIMITS.maxObstacles} objects`) && FULL.obstacles.includes("Delete one"));
  assert.ok(FULL.route.includes(`${LIMITS.maxRoute} waypoints`) && FULL.route.includes("Delete one"));
  assert.equal(sizeNote(12, 8), "");
  assert.equal(sizeNote(LIMITS.minSize, LIMITS.maxSize), "");
  for (const [w, h] of [[3.9, 8], [12, 30.5], [Number.NaN, 8], [0, 0], [-5, 8]]) {
    const note = sizeNote(w, h);
    assert.ok(note.includes(`between ${LIMITS.minSize} and ${LIMITS.maxSize} metres`), `${w} x ${h}`);
  }
});

test("a new map has the document's keys, a start, a goal and nothing else", () => {
  const ed = makeEditor(newMap(10, 6));
  assert.deepEqual(toDocument(ed), { name: "", size: [10, 6], obstacles: [], start: [1, 3, 0], goal: [9, 3], route: [], bots: [] });
  const doc = toDocument(ed);
  doc.size[0] = 99;
  assert.equal(ed.doc.size[0], 10, "toDocument returns a copy");
});

test("snap rounds to the grid without float noise", () => {
  assert.equal(snap(1.13), 1.25);
  assert.equal(snap(0.1), 0);
  assert.equal(snap(-0.13), -0.25);
  assert.equal(snap(0.3, 0.1), 0.3);
  assert.equal(GRID, 0.25);
});

test("adding obstacles snaps them, selects them and keeps them in the map", () => {
  const ed = makeEditor(newMap(10, 6));
  assert.ok(addObstacle(ed, "box", 3.1, 2.9));
  assert.deepEqual(ed.doc.obstacles[0], { kind: "box", x: 3, y: 3, w: 1, h: 1, yaw: 0 });
  assert.deepEqual(ed.selection, { type: "obstacle", index: 0 });
  addObstacle(ed, "wall", 9.9, 0);
  assert.deepEqual(ed.doc.obstacles[1], { kind: "wall", x: 9, y: 0.1, w: 2, h: 0.2, yaw: 0 });
  addObstacle(ed, "cone", 5, 5);
  assert.deepEqual([ed.doc.obstacles[2].w, ed.doc.obstacles[2].h], [KINDS.cone.w, KINDS.cone.h]);
  addObstacle(ed, "box", 5, 3, { w: 50, h: 1 });
  assert.equal(ed.doc.obstacles[3].w, 10, "too wide: shrunk to the map");
  assert.equal(addObstacle(ed, "tree", 1, 1), false);
  while (ed.doc.obstacles.length < LIMITS.maxObstacles) addObstacle(ed, "cone", 1, 1);
  assert.equal(addObstacle(ed, "cone", 1, 1), false);
});

test("start, goal and waypoints snap and stay in the map", () => {
  const ed = makeEditor(newMap(10, 6));
  setStart(ed, -3, 2.1);
  assert.deepEqual(ed.doc.start, [0, 2, 0]);
  setGoal(ed, 12, 7);
  assert.deepEqual(ed.doc.goal, [10, 6]);
  assert.deepEqual(ed.selection, { type: "goal", index: 0 });
  addWaypoint(ed, 4.4, 2.6);
  addWaypoint(ed, 6, 3);
  assert.deepEqual(ed.doc.route, [[4.5, 2.5], [6, 3]]);
  assert.deepEqual(ed.selection, { type: "waypoint", index: 1 });
  while (ed.doc.route.length < LIMITS.maxRoute) addWaypoint(ed, 1, 1);
  assert.equal(addWaypoint(ed, 1, 1), false);
});

test("hit testing finds waypoints, then start and goal, then the top obstacle", () => {
  const ed = makeEditor(newMap(10, 6));
  addObstacle(ed, "box", 5, 3);
  addObstacle(ed, "box", 5.5, 3);
  addWaypoint(ed, 5, 3);
  assert.deepEqual(hitTest(ed, 5.1, 3), { type: "waypoint", index: 0 });
  assert.deepEqual(hitTest(ed, 5.4, 3.4), { type: "obstacle", index: 1 });
  assert.deepEqual(hitTest(ed, 4.6, 3.4), { type: "obstacle", index: 0 });
  assert.deepEqual(hitTest(ed, 1, 3), { type: "start", index: 0 });
  assert.deepEqual(hitTest(ed, 9.2, 3), { type: "goal", index: 0 });
  assert.equal(hitTest(ed, 2, 1), null);
});

test("moving the selection snaps it and keeps it inside; one drag is one undo step", () => {
  const ed = makeEditor(newMap(10, 6));
  assert.equal(moveSelection(ed, 1, 1), false, "nothing selected");
  addObstacle(ed, "box", 3, 3);
  const steps = ed.undo.length;
  for (const x of [3.5, 4.1, 9.9]) moveSelection(ed, x, 3, "drag-1");
  assert.equal(ed.undo.length, steps + 1);
  assert.deepEqual([ed.doc.obstacles[0].x, ed.doc.obstacles[0].y], [9.5, 3]);
  select(ed, { type: "start", index: 0 });
  moveSelection(ed, 2, 2);
  assert.deepEqual(ed.doc.start, [2, 2, 0]);
  select(ed, { type: "goal", index: 0 });
  moveSelection(ed, 20, -1);
  assert.deepEqual(ed.doc.goal, [10, 0]);
  addWaypoint(ed, 5, 5);
  moveSelection(ed, 6, 4);
  assert.deepEqual(ed.doc.route, [[6, 4]]);
});

test("resizing changes only obstacles and respects the part limits and the map", () => {
  const ed = makeEditor(newMap(10, 6));
  setStart(ed, 1, 1);
  assert.equal(resizeSelection(ed, 2, 2), false);
  addObstacle(ed, "box", 5, 3);
  resizeSelection(ed, 2.1, 0.01);
  assert.deepEqual([ed.doc.obstacles[0].w, ed.doc.obstacles[0].h], [2, LIMITS.minPart]);
  resizeSelection(ed, 4, 30);
  const o = ed.doc.obstacles[0];
  assert.ok(o.h <= 6 && o.w <= 4);
  assert.ok(o.y - o.h / 2 >= 0 && o.y + o.h / 2 <= 6);
});

test("rotating turns obstacles and the start in 15 degree steps, wrapped", () => {
  const ed = makeEditor(newMap(10, 6));
  addObstacle(ed, "wall", 5, 3);
  rotateSelection(ed, 1);
  assert.equal(ed.doc.obstacles[0].yaw, Math.round(ROTATE_STEP * 1e6) / 1e6);
  rotateSelection(ed, -2);
  assert.ok(Math.abs(ed.doc.obstacles[0].yaw + ROTATE_STEP) < 1e-6);
  select(ed, { type: "start", index: 0 });
  rotateSelection(ed, 13);
  assert.ok(Math.abs(ed.doc.start[2] + 11 * ROTATE_STEP) < 1e-6, "13 steps is -11 steps");
  select(ed, { type: "goal", index: 0 });
  assert.equal(rotateSelection(ed, 1), false);
  addObstacle(ed, "wall", 9.5, 3, { w: 6, h: 0.2 });
  rotateSelection(ed, 6);
  const wall = ed.doc.obstacles[1];
  assert.ok(wall.y - wall.w / 2 >= -1e-9 && wall.y + wall.w / 2 <= 6 + 1e-9, "turned upright, still inside");
});

test("deleting removes obstacles and waypoints, never the start or goal", () => {
  const ed = makeEditor(newMap(10, 6));
  addObstacle(ed, "box", 3, 3);
  addWaypoint(ed, 5, 5);
  assert.ok(deleteSelection(ed));
  assert.deepEqual(ed.doc.route, []);
  assert.equal(ed.selection, null);
  assert.equal(deleteSelection(ed), false);
  select(ed, { type: "obstacle", index: 0 });
  deleteSelection(ed);
  assert.deepEqual(ed.doc.obstacles, []);
  select(ed, { type: "start", index: 0 });
  assert.equal(deleteSelection(ed), false);
});

test("undo and redo walk the history; a new change clears redo", () => {
  const ed = makeEditor(newMap(10, 6));
  assert.equal(undo(ed), false);
  addObstacle(ed, "box", 3, 3);
  addObstacle(ed, "cone", 6, 3);
  assert.ok(undo(ed));
  assert.equal(ed.doc.obstacles.length, 1);
  assert.deepEqual(ed.selection, { type: "obstacle", index: 0 });
  assert.ok(undo(ed));
  assert.equal(ed.doc.obstacles.length, 0);
  assert.ok(redo(ed));
  assert.ok(redo(ed));
  assert.equal(ed.doc.obstacles.length, 2);
  assert.equal(redo(ed), false);
  undo(ed);
  addWaypoint(ed, 2, 2);
  assert.equal(redo(ed), false);
});

test("map size, name and loading", () => {
  const ed = makeEditor(newMap(10, 6));
  addObstacle(ed, "box", 9, 5);
  addWaypoint(ed, 9.5, 5.5);
  ed.doc.bots.push({ start: [9, 5, 0], route: [[9.5, 1]] });
  assert.ok(setSize(ed, 5, 2));
  assert.deepEqual(ed.doc.size, [5, LIMITS.minSize]);
  for (const [x, y] of [ed.doc.start, ed.doc.goal, ...ed.doc.route, ed.doc.bots[0].start, ...ed.doc.bots[0].route]) {
    assert.ok(inBounds(ed.doc, x, y), `${x},${y}`);
  }
  assert.equal(setSize(ed, 5, 4), false);
  assert.ok(setName(ed, "a"));
  setName(ed, "ab");
  setName(ed, "x".repeat(80));
  assert.equal(ed.doc.name.length, 64);
  undo(ed);
  assert.equal(ed.doc.name, "", "typing a name is one undo step");
  load(ed, { size: [8, 8], start: [1, 1, 0], goal: [7, 7] });
  assert.deepEqual(ed.doc.obstacles, []);
  assert.deepEqual(ed.doc.size, [8, 8]);
  undo(ed);
  assert.deepEqual(ed.doc.size, [5, 4]);
});
