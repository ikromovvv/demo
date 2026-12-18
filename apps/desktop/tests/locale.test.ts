import assert from "node:assert/strict";
import test from "node:test";
import { queueProgressFields } from "../src/queue.ts";
import { dictionary, languages, selectLocale, type Locale } from "../src/locale.ts";

test("explicit language wins over the system, which uses a supported base locale", () => {
  assert.equal(selectLocale("uz", ["fr-CA"]), "uz");
  assert.equal(selectLocale(null, ["ja", "pt-BR", "uz"]), "pt");
  assert.equal(selectLocale("removed", ["de_DE"]), "de");
  assert.equal(selectLocale("__proto__", []), "en");
});

test("every supported locale has distinct copy covering the same labels", () => {
  const supported = Object.keys(languages) as Locale[];
  assert.equal(supported.length, 8);
  const english = dictionary("en");
  for (const locale of supported) {
    const copy = dictionary(locale);
    assert.deepEqual(Object.keys(copy), Object.keys(english));
    assert.ok(Object.values(copy).every((label) => label.trim()));
    if (locale !== "en") {
      for (const field of queueProgressFields) {
        assert.notEqual(copy[`queue_${field}`], english[`queue_${field}`]);
      }
      for (const key of ["revokeHelp", "retryFailed", "retrying", "requeued", "noneRetried", "watchHelp", "watchStart", "watchStop", "watchActive"] as const) {
        assert.notEqual(copy[key], english[key]);
      }
    }
  }
});
