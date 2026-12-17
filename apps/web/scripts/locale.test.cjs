const assert = require("node:assert/strict");
const { test } = require("node:test");
const { LANGS, localeLanguage, persistLanguage, resolveLanguage, syncAccountLanguage } = require("../lib/locale.ts");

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

test("enables exactly the eight languages required by the product", () => {
  assert.deepEqual(Object.keys(LANGS), ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"]);
  for (const [tag, language] of [["pt-BR", "pt"], ["de-AT", "de"], ["fr-CA", "fr"]]) {
    assert.equal(resolveLanguage(() => null, [tag]), language);
    assert.equal(resolveLanguage(() => tag, ["en-GB"]), language);
  }
});

test("saved language overrides browser order and remains persisted", () => {
  let saved = "tr-TR";
  assert.equal(resolveLanguage(() => saved, ["es-MX", "ru-RU"]), "tr");
  persistLanguage("en", (language) => { saved = language; });
  assert.equal(resolveLanguage(() => saved, ["uz-Latn-UZ"]), "en");
});

test("browser preferences select the first enabled language with English as fallback", () => {
  assert.equal(resolveLanguage(() => null, ["ja-JP", "es-MX", "tr-TR"]), "es");
  assert.equal(resolveLanguage(() => null, ["ja-JP", "tr-TR", "ru-RU"]), "tr");
  assert.equal(resolveLanguage(() => null, ["ja-JP", "ru-Cyrl-RU", "uz-Latn-UZ"]), "ru");
  assert.equal(resolveLanguage(() => null, ["ja-JP", "uz-Latn-UZ", "ru-RU"]), "uz");
  assert.equal(resolveLanguage(() => "constructor", ["en-GB", "uz-Latn-UZ"]), "en");
  assert.equal(resolveLanguage(() => "ja", ["ko-KR", "ja-JP"]), "en");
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
  await syncAccountLanguage("ru", () => "current", loadApi);
  assert.deepEqual(writes, [[{ language: "ru" }, "current"]]);
});

test("same-as-auto Russian saves only after the API acknowledges Russian for the current session", async () => {
  let token = "original";
  const selected = resolveLanguage(() => null, ["ru-RU"]);
  const ack = (language) => async () => ({ updateMe: async () => ({ language }) });
  assert.equal(await syncAccountLanguage(selected, () => token, ack("ru")), "saved");
  assert.equal(await syncAccountLanguage(selected, () => token, ack("en")), "failed");
  assert.equal(await syncAccountLanguage(selected, () => token, ack(undefined)), "failed");
  assert.equal(await syncAccountLanguage(selected, () => token, async () => {
    throw new Error("Offline");
  }), "failed");
  const api = async () => ({ updateMe: async (patch, sentToken) => {
    assert.equal(sentToken, "original");
    token = "new-session";
    return patch;
  } });
  assert.equal(await syncAccountLanguage(selected, () => token, api), "stale");
});
