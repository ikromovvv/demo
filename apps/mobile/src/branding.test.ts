import assert from "node:assert/strict";
import { test } from "node:test";
import { brandingAvailable, normalizeBranding } from "./branding.ts";
import { renderRequestErrorKey } from "./logic.ts";
import { translate } from "./i18n.ts";
import { enabledLanguages } from "./locale.ts";

test("normalize text safely and count Unicode code points after NFC", () => {
  assert.deepEqual(normalizeBranding({ intro_text: "  Cafe\u0301  ", outro_text: " ", logo_text: " dl42 " }),
    { intro_text: "Café", logo_text: "DL42" });
  assert.deepEqual(normalizeBranding({ intro_text: "🎬".repeat(32) }), { intro_text: "🎬".repeat(32) });
  assert.equal(normalizeBranding({ outro_text: "🎬".repeat(33) }), null);
  for (const title of [" ".repeat(129), "\nhello", "\t", "x\u0085", "x\u2028", "x\u2029", "\ufeff", "x\u202e", "\ud800", 4, null]) {
    assert.equal(normalizeBranding({ intro_text: title }), null);
  }
  for (const logo of ["xxyyy", "d-l", "é", "ß", "DL 2", "１２", null]) {
    assert.equal(normalizeBranding({ logo_text: logo }), null);
  }
});

test("branding capability is strict and refusal has localized instructions", () => {
  for (const value of [undefined, null, false, 1, "true"]) {
    assert.equal(brandingAvailable({ branding_available: value }), false);
  }
  assert.equal(brandingAvailable({ branding_available: true }), true);
  const key = renderRequestErrorKey(Object.assign(new Error(), { code: "branding_unavailable" }));
  assert.equal(key, "branding.agent");
  assert.equal(new Set(enabledLanguages.map((lang) => translate(lang)(key))).size, enabledLanguages.length);
});
