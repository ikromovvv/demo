import assert from "node:assert/strict";
import { test } from "node:test";
import { heatmapCells, heatmapPath, radarDirectory, radarFor, radarProjection } from "./replayData.ts";
import { projector } from "./logic.ts";

const directory = "https://demo.example/radars";
const entry = { image: "de_inferno.png", pos_x: -2000, pos_y: 4000, scale: 5, size: 1000 };

test("a configured radar directory uses HTTPS or a private development server", () => {
  assert.equal(radarDirectory(directory + "/", false), directory);
  assert.equal(radarDirectory("http://192.168.1.5:3000/radars", true), "http://192.168.1.5:3000/radars");
  assert.equal(radarDirectory("http://192.168.1.5:3000/radars", false), null);
  assert.equal(radarDirectory("http://demo.example/radars", true), null);
  assert.equal(radarDirectory("https://demo.example/radars?token=abc", false), null);
  assert.equal(radarDirectory("", false), null);
});

test("radar calibration places world positions over the same square image", () => {
  const radar = radarFor({ de_inferno: entry }, "de_inferno", directory);
  assert.ok(radar);
  assert.equal(radar.uri, directory + "/de_inferno.png");
  const project = radarProjection(radar, 500);
  assert.deepEqual(project(-2000, 4000), [0, 0]);
  assert.deepEqual(project(500, 1500), [250, 250]);
  assert.deepEqual(project(3000, -1000), [500, 500]);
});

test("missing, invalid and external manifest entries fall back to the grid", () => {
  assert.equal(radarFor({}, "de_inferno", directory), null);
  assert.equal(radarFor(Object.create({ de_inferno: entry }), "de_inferno", directory), null);
  for (const change of [{ scale: 0 }, { pos_y: NaN }, { size: Infinity }, { image: "../other.png" }, { image: "https://other.example/map.png" }]) {
    assert.equal(radarFor({ de_inferno: { ...entry, ...change } }, "de_inferno", directory), null);
  }
});

test("heat cells preserve world Y direction, density and nonzero degenerate bounds", () => {
  const cells = heatmapCells({ map: "de_inferno", samples: 5, bounds: [0, 0, 20, 20], grid: [[1, 0], [0, 4]] }, projector([0, 0, 20, 20], 20, 0));
  assert.deepEqual(cells, [
    { key: "0:0", x: 0, y: 10, width: 10, height: 10, opacity: 0.53 },
    { key: "1:1", x: 10, y: 0, width: 10, height: 10, opacity: 0.9 },
  ]);
  const lone = heatmapCells({ map: "de_inferno", samples: 1, bounds: [0, 0, 0, 0], grid: [[1]] }, projector([0, 0, 0, 0], 100, 10));
  assert.ok(lone[0].width > 0 && lone[0].height > 0);
  assert.deepEqual(heatmapCells({ map: "de_inferno", samples: 0, bounds: [0, 0, 0, 0], grid: [] }, projector([0, 0, 0, 0], 100, 10)), []);
});

test("heatmap filters use the existing match API", () => {
  assert.equal(heatmapPath(29, "all"), "/matches/29/heatmap?side=all");
  assert.equal(heatmapPath(29, "CT", "player&name"), "/matches/29/heatmap?side=CT&steamid=player%26name");
});
