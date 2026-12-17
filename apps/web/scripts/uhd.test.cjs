const assert = require("node:assert/strict");
const { test } = require("node:test");
const { availableUhdSurcharge, effectiveUhdSurcharge, clipCost, DEFAULT_OPTIONS, withUhdSurcharge } = require("../lib/clipOptions.ts");
const { makePreset, readPresets, writePresets } = require("../lib/montagePresets.ts");

test("4K capability requires permission and a safe nonnegative integer price", () => {
  for (const price of [undefined, null, -1, 0.25, "0", NaN, Infinity, Number.MAX_SAFE_INTEGER + 1]) {
    assert.equal(availableUhdSurcharge({ uhd_available: true, uhd_surcharge: price }), null);
  }
  assert.equal(availableUhdSurcharge({ uhd_available: false, uhd_surcharge: 4 }), null);
  assert.equal(availableUhdSurcharge({ uhd_available: true, uhd_surcharge: 0 }), 0);
});

test("saved 4K presets retain quality without persisting the quoted price", () => {
  const draft = { ...DEFAULT_OPTIONS, quality: "2160p", uhd_surcharge: 1 };
  const preset = makePreset("4K", draft);
  const [restored] = readPresets(writePresets([preset]));
  assert.equal(restored.options.quality, "2160p");
  assert.ok(!Object.hasOwn(restored.options, "uhd_surcharge"));
  const current = withUhdSurcharge(draft, 7);
  assert.equal(current.uhd_surcharge, 7);
  assert.equal(clipCost("montage", current), 11);
  assert.deepEqual(withUhdSurcharge(draft, null), DEFAULT_OPTIONS);
  assert.deepEqual(withUhdSurcharge({ ...DEFAULT_OPTIONS, uhd_surcharge: 1 }, 7), DEFAULT_OPTIONS);
});

test("only 4K quotes depend on the delayed 4K capability price", () => {
  for (const quality of ["720p", "1080p", "1440p"]) {
    assert.equal(effectiveUhdSurcharge(quality, 7), effectiveUhdSurcharge(quality, null));
  }
  assert.equal(effectiveUhdSurcharge("2160p", null), null);
  assert.equal(effectiveUhdSurcharge("2160p", 7), 7);
  assert.equal(effectiveUhdSurcharge("2160p", 0), 0);
});
