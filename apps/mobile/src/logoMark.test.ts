import assert from "node:assert/strict";
import { test } from "node:test";
import { normalizeBranding } from "./branding.ts";
import { renderRequestErrorKey } from "./logic.ts";
import { fillLogoCell, isLogoMark, logoMarkAvailable, logoMarkPath, readLogoMark, toggleLogoCell, writeLogoMark } from "./logoMark.ts";

test("drawing encodes 3 × 3 cells as MSB-first pixels and resets an empty mark", () => {
  const { bits } = readLogoMark(undefined);
  const painted = toggleLogoCell(bits, 0);
  const logo = writeLogoMark("67E8F9", painted);
  assert.equal(logo, "67E8F9:" + "4AAAAAAA".repeat(3) + "A".repeat(360));
  assert.deepEqual(painted, readLogoMark(logo).bits);
  assert.equal(logoMarkPath(painted), "M0 0h3v1h-3zM0 1h3v1h-3zM0 2h3v1h-3z");
  const last = toggleLogoCell(painted, 255);
  assert.equal(fillLogoCell(last, 255), true);
  assert.equal(last[287], 7);
  assert.equal(writeLogoMark("67E8F9", toggleLogoCell(painted, 0)), "");
});

test("raw logo marks must have a canonical nonempty mask and cannot share a monogram", () => {
  const mask = "+".repeat(384);
  const logo_mark = "FFC667:" + mask;
  assert.equal(isLogoMark(logo_mark), true);
  for (const input of ["FFC667:" + "A".repeat(384), "ffc667:" + mask, "FFC667:" + mask.slice(1), "FFC667:" + mask.slice(1) + "=", "FFC667:" + mask + "\n", null]) {
    assert.equal(normalizeBranding({ logo_mark: input }), null);
  }
  assert.deepEqual(normalizeBranding({ logo_mark: "" }), {});
  assert.deepEqual(normalizeBranding({ logo_mark, intro_text: " Hello " }), { logo_mark, intro_text: "Hello" });
  assert.equal(normalizeBranding({ logo_mark, logo_text: "DL" }), null);
  assert.equal(logoMarkAvailable({ logo_mark_available: "true" }), false);
  assert.equal(logoMarkAvailable({ logo_mark_available: true }), true);
  assert.equal(renderRequestErrorKey(Object.assign(new Error(), { code: "logo_mark_unavailable" })), "logo.agent");
});
