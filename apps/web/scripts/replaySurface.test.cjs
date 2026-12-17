const assert = require("node:assert/strict");
const { test } = require("node:test");
const { buildReplaySurface, SURFACE_CELL } = require("../lib/replaySurface.ts");

const center = SURFACE_CELL / 2;
const sample = (x, y, z, hp = 100) => [x, y, 0, hp, z];

test("the same horizontal cell keeps distinct observed height bands", () => {
  const p = { player: [sample(10, 10, 13), sample(20, 20, 5), sample(20, 30, 77), sample(-1, -10, -3)] };
  assert.deepEqual(buildReplaySurface(p), [
    { x: center, y: center, z: 5 },
    { x: center, y: center, z: 77 },
    { x: -center, y: -center, z: -3 },
  ]);
});

test("missing, non-finite and dead samples leave no tiles", () => {
  const p = { player: [null, [30, 30, 0, 100], sample(1, 1, 2, 0), sample(NaN, 1, 3),
    sample(1, Infinity, 4), sample(1, 1, -Infinity), sample(1, 1, 4, Infinity)] };
  assert.deepEqual(buildReplaySurface(p), []);
  assert.deepEqual(buildReplaySurface({}), []);
});

test("sparse trajectories leave intervening cells empty", () => {
  const p = { player: [sample(0, 0, 0), sample(4 * SURFACE_CELL, 0, 0)] };
  assert.deepEqual(buildReplaySurface(p), [
    { x: center, y: center, z: 0 },
    { x: 4 * SURFACE_CELL + center, y: center, z: 0 },
  ]);
});

test("dense rounds have a deterministic tile cap across player order", () => {
  const a = Array.from({ length: 1400 }, (_, i) => sample(i * SURFACE_CELL, 0, i % 32));
  const b = Array.from({ length: 1400 }, (_, i) => sample(i * SURFACE_CELL, SURFACE_CELL, 10));
  const tiles = buildReplaySurface({ a, b });
  assert.equal(tiles.length, 2048);
  assert.deepEqual(buildReplaySurface({ b, a }), tiles);
  assert.equal(tiles[2047].x, 647 * SURFACE_CELL + center);
});
