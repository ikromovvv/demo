import assert from "node:assert/strict";
import { test } from "node:test";
import { translate } from "./i18n.ts";
import { enabledLanguages, languageNames, normalizeLocale, resolveLanguage, systemLanguage } from "./locale.ts";

test("normalizes regional and script variants of the eight planned languages", () => {
  const examples = ["en-GB", "uz-Latn-UZ", "ru-RU", "tr-TR", "es-MX", "pt-BR", "de_DE", " FR-ca "];
  assert.deepEqual(examples.map(normalizeLocale), ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"]);
  assert.equal(normalizeLocale("en--US"), undefined);
  assert.equal(normalizeLocale("ja-JP"), undefined);
});

test("saved supported locale takes precedence over system locale", () => {
  assert.equal(resolveLanguage("en", "uz-Latn-UZ"), "en");
  assert.equal(resolveLanguage("uz", "en-GB"), "uz");
  assert.equal(resolveLanguage("ru-RU", "uz-Latn-UZ"), "ru");
});

test("missing and disabled choices fall back to the supported system language or English", () => {
  assert.equal(resolveLanguage(null, "uz-Latn-UZ"), "uz");
  assert.equal(resolveLanguage("ja-JP", "uz-Latn-UZ"), "uz");
  assert.equal(resolveLanguage(null, "ru-KZ"), "ru");
  assert.equal(resolveLanguage("ja-JP", "it-IT"), "en");
  assert.equal(resolveLanguage(null, "tr-TR"), "tr");
  assert.equal(resolveLanguage("tr-TR", "uz-Latn-UZ"), "tr");
  assert.equal(resolveLanguage("uz", "tr-TR"), "uz");
  assert.equal(resolveLanguage(), "en");
});

test("Intl locale detection falls back to English when unavailable", () => {
  assert.equal(systemLanguage(() => "uz-Latn-UZ"), "uz");
  assert.equal(systemLanguage(() => "tr-TR"), "tr");
  assert.equal(systemLanguage(() => { throw new Error("Intl unavailable"); }), "en");
});

test("both pickers expose only supported languages", () => {
  assert.deepEqual(enabledLanguages, ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"]);
  assert.equal(languageNames.tr, "Türkçe");
});

test("Russian regional tags select the Russian catalog and substitute placeholders", () => {
  const lang = resolveLanguage("ru-RU", "en-US");
  const t = translate(lang);
  assert.equal(t("regionalTitle"), "Регион и время");
  assert.equal(t("coach.inMatches", { n: 2, of: 5 }), "Матчи: 2 из 5");
});

test("Turkish regional tags select the Turkish catalog and substitute placeholders", () => {
  const t = translate(resolveLanguage("tr-TR", "en-US"));
  assert.equal(t("regionalTitle"), "Bölge ve saat");
  assert.equal(t("coach.inMatches", { n: 2, of: 5 }), "5 maçın 2 tanesinde");
});

test("Spanish regional tags support saved and automatic choices", () => {
  assert.equal(languageNames.es, "Español");
  assert.equal(resolveLanguage("es-ES", "en-US"), "es");
  assert.equal(resolveLanguage("en", "es-MX"), "en");
  const detected = systemLanguage(() => "es-MX");
  assert.equal(detected, "es");
  assert.equal(translate(detected)("round", { n: 7 }), "Ronda 7");
});

test("Portuguese, German and French honor device language and saved overrides", () => {
  for (const [tag, code, label, round, notification] of [
    ["pt-BR", "pt", "Português", "Rodada 7", "Análise da partida pronta"],
    ["de-CH", "de", "Deutsch", "Runde 7", "Matchanalyse ist fertig"],
    ["fr-CA", "fr", "Français", "Manche 7", "L’analyse de la partie est prête"],
  ] as const) {
    assert.equal(systemLanguage(() => tag), code);
    assert.equal(resolveLanguage(tag, "en-US"), code);
    assert.equal(resolveLanguage("en", tag), "en");
    assert.equal(languageNames[code], label);
    assert.equal(translate(code)("round", { n: 7 }), round);
    assert.equal(translate(code)("n.analysis_done"), notification);
  }
});
