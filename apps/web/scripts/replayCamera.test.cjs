const assert = require("node:assert/strict");
const { test } = require("node:test");
const { createReplayCameraView, replayCameraDistance, replayExtents, replayPlayerSample, REPLAY_FOV } = require("../lib/replayCamera.ts");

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

async function cameraFixture() {
  const { Vector3 } = await import("three");
  const position = new Vector3();
  const target = new Vector3();
  const center = new Vector3(20, 40, 60);
  const frameForWidth = (width) => center.clone().addScaledVector(
    new Vector3(0, 1, 1).normalize(), replayCameraDistance(600, width / 420),
  );
  const home = frameForWidth(1280);
  const view = createReplayCameraView(position, target, center, home, () => {});
  view.fit();
  return { position, target, center, frameForWidth, view, Vector3 };
}

test("following a different player preserves the free orbit and seeking into a gap restores it", async () => {
  const { position, target, view, Vector3 } = await cameraFixture();
  const manualPosition = new Vector3(1400, 400, 200);
  const manualTarget = new Vector3(340, 45, -60);
  position.copy(manualPosition);
  target.copy(manualTarget);

  view.follow(true);
  position.set(300, 400, 500);
  target.set(0, 100, 130);
  view.follow(true);
  position.set(12, 180, -90);
  target.set(230, 90, 85);
  view.resize(new Vector3(0, 2000, 2000));
  assert.deepEqual(position.toArray(), [12, 180, -90]);
  assert.deepEqual(target.toArray(), [230, 90, 85]);

  view.follow(false);
  assert.deepEqual(position, manualPosition);
  assert.deepEqual(target, manualTarget);
  // Orbiting during the gap defines the next free pose.
  position.addScalar(10);
  target.addScalar(20);
  view.follow(true);
  position.set(330, 188, 600);
  target.set(200, 30, 50);
  view.follow(false);
  assert.deepEqual(position, manualPosition.addScalar(10));
  assert.deepEqual(target, manualTarget.addScalar(20));
});

test("portrait resize updates an untouched fit while following and keeps the live camera", async () => {
  const { position, target, center, frameForWidth, view } = await cameraFixture();
  view.follow(true);
  position.set(300, 400, 500);
  target.set(900, 100, 130);
  const portrait = frameForWidth(320);
  view.resize(portrait);
  assert.deepEqual(position.toArray(), [300, 400, 500]);
  view.follow(false);
  assert.deepEqual(position, portrait);
  assert.deepEqual(target, center);
  view.resize(frameForWidth(260));
  assert.deepEqual(position, frameForWidth(260));
});

test("fit exits follow and a new round starts from its own framing", async () => {
  const { position, target, center, frameForWidth, view } = await cameraFixture();
  position.set(553, 128, -200);
  view.follow(true);
  position.set(11, 222, 333);
  view.fit();
  view.follow(false);
  assert.deepEqual(position, frameForWidth(1280));
  assert.deepEqual(target, center);
  position.set(800, 300, 900);

  const nextRound = await cameraFixture();
  nextRound.view.resize(nextRound.frameForWidth(320));
  assert.deepEqual(nextRound.position, nextRound.frameForWidth(320));
  assert.deepEqual(position.toArray(), [800, 300, 900]);
});

test("malformed samples cannot set the camera position or heading", () => {
  assert.equal(replayPlayerSample([0, 2, 45, 100]), true);
  assert.equal(replayPlayerSample([0, 2, 45, 0, 500]), true);
  for (const invalid of [null, [], [NaN, 2, 45, 100], [0, 2, Infinity, 100], [0, 2, 45]]) {
    assert.equal(replayPlayerSample(invalid), false);
  }
});
