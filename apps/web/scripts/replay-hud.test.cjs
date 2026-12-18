const assert = require("node:assert/strict");
const { test } = require("node:test");
const { calibratedRadarProjector, equipmentAtSample, panRadar, placeRadarLabels, RADAR_HOME, radarRoundEnd, radarSample,
  radarTimeline, readRadarCalibration, sampleAtTick, zoomRadar } = require("../lib/replayHud.ts");

test("radar zoom preserves its anchor and panning stops at the frame edge", () => {
  const zoomed = zoomRadar(RADAR_HOME, 2, 640, 250, 300);
  assert.deepEqual(zoomed, { zoom: 2, x: -250, y: -300 });
  assert.deepEqual(panRadar(zoomed, 500, -1000, 640), { zoom: 2, x: 0, y: -640 });
  assert.deepEqual(zoomRadar(zoomed, 0.5, 640), RADAR_HOME);
  assert.equal(zoomRadar(zoomed, 99, 640).zoom, 3);
});

test("labels stay in view and avoid neighboring labels in crowded positions", () => {
  for (const [x, y] of [[320, 320], [2, 630]]) {
    const markers = Array.from({ length: 10 }, (_, i) => ({ x: x + i, y, width: 94 }));
    const boxes = placeRadarLabels(markers, 640, 26, 17).filter(Boolean);
    assert.ok(boxes.length >= 7);
    boxes.forEach((a, i) => {
      assert.ok(a.x >= 0 && a.y >= 0 && a.x + a.w <= 640 && a.y + a.h <= 640);
      for (const b of boxes.slice(i + 1)) {
        assert.ok(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
      }
    });
  }
});

test("samples use the reported tick spacing, turn through the short arc, and keep gaps", () => {
  assert.deepEqual(sampleAtTick([100, 120, 180], 150), { index: 1, fraction: 0.5 });
  assert.deepEqual(sampleAtTick([100], 100), { index: 0, fraction: 0 });
  assert.deepEqual(sampleAtTick([100, 120], 120), { index: 1, fraction: 0 });
  assert.deepEqual(radarSample([[0, 0, 350, 90], [10, 20, 10, 85]], 0, 0.5), [5, 10, 360, 90]);
  assert.equal(radarSample([null, [10, 20, 0, 100]], 0, 0.9), null);
  assert.deepEqual(radarSample([[0, 0, 20, 50], [10, 20, 100, 0]], 0, 0.9), [0, 0, 20, 50]);
});

test("event timeline merges the actual events and only shows ticks inside the available recording", () => {
  const data = {
    t: [100, 120, 200],
    kills: [{ tick: 150, attacker: "a", victim: "b" }, { tick: 222, attacker: "b", victim: "a" }],
    events: [
      { tick: 190, kind: "smoke" }, { tick: 80, kind: "flash" }, { tick: 110, kind: "plant" },
    ],
  };
  assert.deepEqual(radarTimeline(data).map(({ tick, label }) => [tick, label]), [
    [110, "r3.plant"], [150, "r3.kill"], [190, "rp.k.smoke"],
  ]);
  assert.equal(radarRoundEnd({ ...data, end_tick: 225 }), 225);
  assert.equal(radarRoundEnd({ ...data, end_tick: 175 }), 200);
  assert.deepEqual(radarTimeline({ ...data, end_tick: 225 }).map((event) => event.tick), [110, 150, 190, 222]);
});

test("equipment follows the current sample index and clears across recording gaps", () => {
  const start = [0, 0, "Glock-18", 2, 0];
  const next = [1800, 100, "ak47", 0, 26];
  const track = [[1, start], [3, null], [4, next]];
  assert.equal(equipmentAtSample(undefined, 2), null);
  assert.equal(equipmentAtSample(track, 0), null);
  assert.deepEqual(equipmentAtSample(track, 2), start);
  assert.equal(equipmentAtSample(track, 3), null);
  assert.deepEqual(equipmentAtSample(track, 4), next);
  assert.deepEqual(equipmentAtSample(track, 2), start);
});

test("radar projection uses calibrated origin and scale only for a valid local image", () => {
  const settings = { image: "authorized-map.png", pos_x: -1000, pos_y: 800, scale: 4, size: 1024 };
  const project = calibratedRadarProjector(readRadarCalibration(settings), 640);
  assert.deepEqual(project(-1000, 800), [0, 0]);
  assert.deepEqual(project(1048, -1248), [320, 320]);
  assert.deepEqual(project(3096, -3296), [640, 640]);
  for (const details of [{ image: "../map.png" }, { image: "https://map.test/map.png" }, { scale: 0 }, { scale: Infinity }, { size: -1 }]) {
    assert.equal(readRadarCalibration({ ...settings, ...details }), null);
  }
});
