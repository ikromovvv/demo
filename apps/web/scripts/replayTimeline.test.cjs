const { test } = require("node:test");
const assert = require("node:assert/strict");
const { buildReplayTimeline, clampSeek, replayFrame, sampleAt, bombAt } = require("../lib/replayTimeline.ts");

const event = (kind, tick) => ({ kind, tick, x: 30, y: 50, steamid: "9", end: null });

test("sorts kills, utility and bomb markers by their recorded ticks", () => {
  const kills = [{ tick: 45, attacker: "9", victim: "10", weapon: "awp", headshot: false }];
  const events = [event("defuse", 70), event("smoke", 32), event("plant", 62), event("flash", NaN)];
  const timeline = buildReplayTimeline({ t: [20, 44, 100], start_tick: 11, kills, events });
  assert.deepEqual([timeline.start, timeline.end, timeline.duration], [20, 100, 80]);
  assert.deepEqual(timeline.markers.map(({ kind, tick }) => [kind, tick]), [
    ["smoke", 32], ["kill", 45], ["plant", 62], ["defuse", 70],
  ]);
  assert.equal(timeline.markers[1].kill, kills[0]);
  assert.equal(timeline.markers[2].event, events[2]);
  assert.equal(events[0].tick, 70);
});

test("bomb phases support defuse, explosion, replacement and backwards seeking", () => {
  const plant = event("plant", 8), secondPlant = event("plant", 20), lastPlant = event("plant", 25);
  const { bombPhases } = buildReplayTimeline({
    t: [1, 40], start_tick: 1, kills: [],
    events: [lastPlant, event("explode", 30), event("defuse", 16), event("defuse", 6), plant, secondPlant],
  });
  assert.equal(bombAt(bombPhases, 7), null);
  assert.equal(bombAt(bombPhases, 8), plant);
  assert.equal(bombAt(bombPhases, 16), null);
  assert.equal(bombAt(bombPhases, 20), secondPlant);
  assert.equal(bombAt(bombPhases, 25), lastPlant);
  assert.equal(bombAt(bombPhases, 30), null);
  assert.equal(bombAt(bombPhases, 9), plant);
});

test("seek clamps and interpolation uses irregular sample intervals", () => {
  assert.equal(clampSeek(-9, 90), 0);
  assert.equal(clampSeek(Infinity, 90), 90);
  assert.equal(clampSeek(NaN, 90), 0);
  assert.equal(clampSeek(9, 0), 0);
  const ticks = [100, 120, 180, 240];
  assert.deepEqual(replayFrame(ticks, 50), { index: 1, fraction: .5, tick: 150 });
  assert.deepEqual(replayFrame(ticks, 900), { index: 3, fraction: 0, tick: 240 });
  assert.deepEqual(replayFrame([100, 100, 150], -1), { index: 1, fraction: 0, tick: 100 });
  assert.deepEqual(replayFrame([100], 30), { index: 0, fraction: 0, tick: 100 });
  assert.equal(replayFrame([], 30), null);
  const timeline = buildReplayTimeline({ t: [], start_tick: 42, kills: [] });
  assert.deepEqual([timeline.start, timeline.end, timeline.duration], [42, 42, 0]);
});

test("sampling preserves recorded values and avoids filling in missing positions or heights", () => {
  const ticks = [100, 110, 120, 145, 195];
  const samples = [[4, 10, 20, 100, 50], null, [10, 30, 25, 100, 100], [20, 40, 30, 20, 0], [25, 50, 50, 0]];
  assert.equal(sampleAt(samples, replayFrame(ticks, 5)), null);
  assert.equal(sampleAt(samples, replayFrame(ticks, 15)), null);
  assert.equal(sampleAt(samples, replayFrame(ticks, 20)), samples[2]);
  assert.deepEqual(sampleAt(samples, replayFrame(ticks, 32.5)), [15, 35, 25, 100, 50]);
  assert.deepEqual(sampleAt(samples, replayFrame(ticks, 70)), [22.5, 45, 30, 20]);
  assert.equal(sampleAt(samples, replayFrame(ticks, 200)), samples[4]);
  assert.equal(sampleAt(samples, replayFrame([], 0)), null);
});

test("3D sampling interpolates recorded pitch and preserves older optional fields", () => {
  const ticks = [100, 120, 160, 180];
  const samples = [[4, 10, 20, 100, 50, -25], [8, 20, 30, 90, 70, 15], [12, 24, 50, 60, 90], [16, 28, 70, 50]];
  assert.deepEqual(sampleAt(samples, replayFrame(ticks, 10)), [6, 15, 20, 100, 60, -5]);
  assert.equal(sampleAt(samples, replayFrame(ticks, 20)), samples[1]);
  assert.deepEqual(sampleAt(samples, replayFrame(ticks, 40)), [10, 22, 30, 90, 80]);
  assert.deepEqual(sampleAt(samples, replayFrame(ticks, 70)), [14, 26, 50, 60]);
});

test("events before the first sample and after the last sample remain seekable", () => {
  const plant = event("plant", 7);
  const defuse = event("defuse", 30);
  const timeline = buildReplayTimeline({ t: [10, 20], start_tick: 5, kills: [], events: [plant, defuse] });
  assert.deepEqual([timeline.start, timeline.end, timeline.duration], [7, 30, 23]);
  assert.equal(bombAt(timeline.bombPhases, timeline.start), plant);
  const defuseSeek = clampSeek(defuse.tick - timeline.start, timeline.duration);
  assert.equal(defuseSeek, 23);
  assert.equal(bombAt(timeline.bombPhases, timeline.start + defuseSeek), null);
});

test("a single recorded sample still allows seeking to a later explosion", () => {
  const plant = event("plant", 12);
  const explode = event("explode", 56);
  const timeline = buildReplayTimeline({ t: [10], start_tick: 10, kills: [], events: [explode, plant] });
  assert.deepEqual([timeline.start, timeline.end, timeline.duration], [10, 56, 46]);
  const explosionSeek = clampSeek(explode.tick - timeline.start, timeline.duration);
  assert.equal(bombAt(timeline.bombPhases, timeline.start + explosionSeek - 1), plant);
  assert.equal(bombAt(timeline.bombPhases, timeline.start + explosionSeek), null);
});
