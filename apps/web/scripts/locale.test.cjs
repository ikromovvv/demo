const assert = require("node:assert/strict");
const { test } = require("node:test");
const { localeLanguage, persistLanguage, resolveLanguage, syncAccountLanguage } = require("../lib/locale.ts");

test("normalizes regional language tags for the eight specified languages", () => {
  for (const [tag, language] of Object.entries({
    "en-GB": "en",
    "uz-Latn-UZ": "uz",
    "ru-RU": "ru",
    "tr-TR": "tr",
    "es-MX": "es",
    "pt-BR": "pt",
    "de-AT": "de",
    "fr-CA": "fr",
  })) {
    assert.equal(localeLanguage(tag), language);
  }
  assert.equal(localeLanguage("bad_locale"), undefined);
});

test("saved language overrides browser order and remains persisted", () => {
  let saved = "uz";
  assert.equal(resolveLanguage(() => saved, ["en-GB"]), "uz");
  persistLanguage("en", (language) => { saved = language; });
  assert.equal(resolveLanguage(() => saved, ["uz-Latn-UZ"]), "en");
});

test("browser preferences select the first enabled language with English as fallback", () => {
  assert.equal(resolveLanguage(() => null, ["pt-BR", "uz-Latn-UZ", "en-GB"]), "uz");
  assert.equal(resolveLanguage(() => "constructor", ["en-GB", "uz-Latn-UZ"]), "en");
  assert.equal(resolveLanguage(() => "fr", ["pt-BR", "ja-JP"]), "en");
  assert.equal(resolveLanguage(() => null, []), "en");
});

test("denied storage does not prevent reading browser preferences or choosing a language", () => {
  const denied = () => { throw new Error("Storage unavailable"); };
  assert.equal(resolveLanguage(denied, ["uz-Latn-UZ"]), "uz");
  assert.doesNotThrow(() => persistLanguage("en", denied));
});

test("session changes before the API loads prevent syncing to the new account", async () => {
  for (const replacement of [null, "next-session"]) {
    let token = "original-session";
    let loaded;
    const writes = [];
    const pending = syncAccountLanguage("uz", () => token, () => new Promise((resolve) => { loaded = resolve; }));
    token = replacement;
    loaded({ updateMe: async (...args) => { writes.push(args); } });
    await pending;
    assert.deepEqual(writes, []);
  }
});

test("only a nonempty current session can dispatch a preference update", async () => {
  const writes = [];
  const loadApi = async () => ({ updateMe: async (...args) => { writes.push(args); } });
  let loads = 0;
  const countLoad = async () => { loads++; return loadApi(); };
  for (const token of [null, ""]) {
    await syncAccountLanguage("en", () => token, countLoad);
  }
  await syncAccountLanguage("en", () => { throw new Error("Storage unavailable"); }, countLoad);
  assert.equal(loads, 0);
  await syncAccountLanguage("uz", () => "current", loadApi);
  assert.deepEqual(writes, [[{ language: "uz" }, "current"]]);
});
