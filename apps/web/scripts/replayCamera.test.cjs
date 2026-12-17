const assert = require("node:assert/strict");
const { test } = require("node:test");
const { replayCameraDistance, replayExtents, REPLAY_FOV } = require("../lib/replayCamera.ts");

test("home framing fits opposing players and vertically separated samples on narrow screens", () => {
  const extents = replayExtents({ a: [[-600, 0, 0, 100, 0]], b: [[600, 0, 0, 100, 520]] }, null);
  assert.equal(extents.x, 0);
  assert.equal(extents.z, 260);
  assert.ok(extents.radius > Math.hypot(600, 260));
  const vertical = REPLAY_FOV * Math.PI / 360;
  for (const width of [260, 320, 390, 720, 1280]) {
    const aspect = width / 420;
    const halfFov = Math.min(vertical, Math.atan(Math.tan(vertical) * aspect));
    const angle = Math.asin(extents.radius / replayCameraDistance(extents.radius, aspect));
    assert.ok(angle <= halfFov + 1e-12);
  }
  assert.ok(replayCameraDistance(extents.radius, 320 / 420) > replayCameraDistance(extents.radius, 1280 / 420));
});

test("camera sizing distinguishes flat, absent and dead height data", () => {
  const fallback = replayExtents({ a: [null] }, [-100, 0, 500, 300]);
  assert.equal(fallback.hasSamples, false);
  assert.equal(fallback.x, 200);
  const flat = replayExtents({ a: [[-600, 0, 0, 100]] }, null);
  assert.equal(flat.hasSamples, true);
  assert.equal(flat.hasHeight, false);
  const dead = replayExtents({ a: [[-600, 0, 0, 0, 40]] }, null);
  assert.equal(dead.hasHeight, true);
});
