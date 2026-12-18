const assert = require("node:assert/strict");
const { test } = require("node:test");
const { calibratedRadarPlane, calibratedRadarProjector, loadRadarAsset, readRadarCalibration } = require("../lib/radarCalibration.ts");

const settings = {
  image: "authorized-map.png", pos_x: -1000, pos_y: 800, scale: 4, size: 1024,
  control_points: [
    { world: [-1000, 800], pixel: [0, 0] },
    { world: [1048, -1248], pixel: [512, 512] },
    { world: [3096, 800], pixel: [1024, 0] },
  ],
};

test("2D projection and 3D plane use the same world rectangle and image orientation", () => {
  const calibration = readRadarCalibration(settings);
  assert.ok(calibration);
  const project = calibratedRadarProjector(calibration, 640);
  const { x, y, side } = calibratedRadarPlane(calibration);
  assert.deepEqual(project(x - side / 2, y + side / 2), [0, 0]);
  assert.deepEqual(project(x, y), [320, 320]);
  assert.deepEqual(project(x + side / 2, y - side / 2), [640, 640]);
});

test("calibration rejects missing, collinear and poorly aligned points", () => {
  const [first, second] = settings.control_points;
  for (const details of [
    { image: "../map.png" }, { image: "https://map.test/map.png" }, { scale: 0 }, { scale: Infinity }, { size: -1 },
    { control_points: undefined }, { control_points: [first, second] },
    { control_points: [first, second, { world: [3096, -3296], pixel: [1024, 1024] }] },
    { control_points: [...settings.control_points, { world: [1048, -1248], pixel: [516, 516] }] },
    { control_points: [...settings.control_points, { world: [-1000, 800], pixel: [-1, 0] }] },
  ]) {
    assert.equal(readRadarCalibration({ ...settings, ...details }), null);
  }
  const half = { ...settings, size: 512, scale: 8, control_points: [
    { world: first.world, pixel: [2.5, 0] }, { world: second.world, pixel: [256, 256] },
    { world: settings.control_points[2].world, pixel: [512, 0] },
  ] };
  assert.ok(readRadarCalibration(half));
  half.control_points[0].pixel = [2.51, 0];
  assert.equal(readRadarCalibration(half), null);
});

test("the same-origin loader validates dimensions and releases the image on round cancellation", async (context) => {
  context.mock.method(globalThis, "fetch", async () => Response.json({ de_fixture: settings }));
  let image;
  class ImageStub {
    constructor() { image = this; }
    removeAttribute(name) { assert.equal(name, "src"); this.src = ""; }
  }
  const previous = globalThis.Image;
  globalThis.Image = ImageStub;
  context.after(() => { globalThis.Image = previous; });

  const loader = async () => {
    const controller = new AbortController();
    const result = loadRadarAsset("de_fixture", controller.signal);
    await new Promise(setImmediate);
    assert.equal(image.src, "/radars/authorized-map.png");
    return { controller, result };
  };
  const valid = await loader();
  image.naturalWidth = image.naturalHeight = 1024;
  image.onload();
  assert.equal((await valid.result).img, image);
  const wrongSize = await loader();
  image.naturalWidth = 1024;
  image.naturalHeight = 960;
  image.onload();
  assert.equal(await wrongSize.result, null);
  const cancelled = await loader();
  cancelled.controller.abort();
  assert.equal(await cancelled.result, null);
  assert.equal(image.src, "");
  assert.equal(image.onload, null);
  assert.equal(await loadRadarAsset("constructor", new AbortController().signal), null);
});
