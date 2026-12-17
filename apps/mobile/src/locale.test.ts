import assert from "node:assert/strict";
import { test } from "node:test";
import { nextLanguage, normalizeLocale, resolveLanguage, systemLanguage } from "./locale.ts";

test("normalizes regional and script variants of the eight planned languages", () => {
  const examples = ["en-GB", "uz-Latn-UZ", "ru-RU", "tr-TR", "es-MX", "pt-BR", "de_DE", " FR-ca "];
  assert.deepEqual(examples.map(normalizeLocale), ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"]);
  assert.equal(normalizeLocale("en--US"), undefined);
  assert.equal(normalizeLocale("ja-JP"), undefined);
});

test("saved supported locale takes precedence over system locale", () => {
  assert.equal(resolveLanguage("en", "uz-Latn-UZ"), "en");
  assert.equal(resolveLanguage("uz", "en-GB"), "uz");
});

test("missing and disabled choices fall back to the supported system language or English", () => {
  assert.equal(resolveLanguage(null, "uz-Latn-UZ"), "uz");
  assert.equal(resolveLanguage("pt-BR", "uz-Latn-UZ"), "uz");
  assert.equal(resolveLanguage("ru-RU", "de-DE"), "en");
  assert.equal(resolveLanguage(), "en");
});

test("Intl locale detection falls back to English when unavailable", () => {
  assert.equal(systemLanguage(() => "uz-Latn-UZ"), "uz");
  assert.equal(systemLanguage(() => { throw new Error("Intl unavailable"); }), "en");
});

test("both pickers cycle only through enabled languages", () => {
  assert.equal(nextLanguage("en"), "uz");
  assert.equal(nextLanguage("uz"), "en");
});
