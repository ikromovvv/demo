const assert = require("node:assert/strict");
const { test } = require("node:test");
const { pathTiles, createPathBackdrop } = require("../lib/path-backdrop.ts");

const heat = { bounds: [-10, -20, 50, 10], grid: [[1, 0, 0], [2, 4, 0], [0, 0, 10]] };
const project = (x, y) => [x + 20, 50 - y];

test("world bounds and north-facing rows match replay projection", () => {
  const [bottom, above, right, diagonal] = pathTiles(heat, project);
  assert.deepEqual([bottom.left, bottom.top, bottom.right, bottom.bottom], [10, 60, 30, 70]);
  assert.deepEqual([diagonal.left, diagonal.top, diagonal.right, diagonal.bottom], [50, 40, 70, 50]);
  assert.equal(bottom.north, false);
  assert.equal(above.south, false);
  assert.equal(above.east, false);
  assert.equal(right.west, false);
  assert.ok(bottom.density < above.density && above.density < right.density);
  assert.equal(diagonal.density, 1);
});

test("empty cells stay open and diagonal samples are isolated", () => {
  const tiles = pathTiles(heat, project);
  assert.equal(tiles.length, 4);
  const last = tiles.at(-1);
  assert.ok(last.north && last.east && last.south && last.west);
  assert.ok(tiles[2].north && tiles[2].east);
});

test("missing, degenerate and malformed data leave the fallback grid intact", () => {
  for (const grid of [[], [[0]], [[-1]], [[NaN]], [[1, 1]], [[1], [2, 3]], Array(129).fill([])]) {
    assert.deepEqual(pathTiles({ ...heat, grid }, project), []);
  }
  assert.deepEqual(pathTiles({ ...heat, bounds: [0, 2, 0, 7] }, project), []);
  assert.deepEqual(pathTiles(heat, () => [NaN, 0]), []);
  assert.equal(createPathBackdrop(heat, project, 640), null);
});

test("a full 48 by 48 grid only projects each axis boundary once", () => {
  let calls = 0;
  const grid = Array.from({ length: 48 }, () => Array(48).fill(10));
  const tiles = pathTiles({ ...heat, grid }, (x, y) => { calls++; return project(x, y); });
  assert.equal(calls, 98);
  assert.equal(tiles.length, 2304);
  assert.equal(tiles.filter(tile => tile.north || tile.east || tile.south || tile.west).length, 188);
});

test("rasterized layer outlines the perimeter and leaves shared edges unpainted", (t) => {
  const strokes = [], fills = [];
  const ctx = {
    createLinearGradient: () => ({ addColorStop() {} }),
    stroke: path => strokes.push(path.lines),
    fillRect: (...rect) => fills.push(rect),
    translate() {}, fill() {}, save() {}, clip() {}, restore() {},
  };
  const canvas = { getContext: () => ctx };
  global.document = { createElement: () => canvas };
  global.Path2D = class {
    lines = [];
    moveTo(x, y) { this.start = [x, y]; }
    lineTo(x, y) { this.lines.push([...this.start, x, y]); this.start = [x, y]; }
    closePath() {}
  };
  t.after(() => { delete global.document; delete global.Path2D; });
  const input = { map:"test", bounds: [0, 0, 20, 20], grid: [[1, 2], [0, 0]] };
  const layer = createPathBackdrop(input, project, 640);
  assert.equal(layer, canvas);
  assert.deepEqual([layer.width, layer.height], [640, 640]);
  assert.deepEqual(fills.slice(-2), [[20, 40, 10, 10], [30, 40, 10, 10]]);
  assert.equal(strokes.length, 3);
  assert.equal(strokes[0].length, 10);
  assert.ok(strokes[0].every(([x, , endX]) => x !== 30 || endX !== 30));
});

test("3D floor and 2D projection share the same centre and north on non-square bounds", () => {
  const { tacticalFrame } = require("../lib/path-backdrop.ts");
  const frame = tacticalFrame([-100, 10, 300, 110], 1280);
  assert.deepEqual(frame.project(frame.x,frame.y), [640,640]);
  assert.ok(frame.project(frame.x-frame.side/2,frame.y+frame.side/2).every(v=>Math.abs(v)<1e-9));
  assert.ok(frame.project(0,10)[1] > frame.project(0,110)[1]);
});
