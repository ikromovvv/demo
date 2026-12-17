const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

function loadComponent(file, lang = "ru") {
  const source = readFileSync(require.resolve(file), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const exports = {};
  compileFunction(outputText, ["require", "exports"])((id) => {
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang }), LangSwitch: () => null };
    if (id === "@/components/Logo") return { Logo: () => null };
    if (id === "@/lib/support-files") return {};
    return require(id);
  }, exports);
  return exports;
}

test("Russian legal navigation labels the English fallback and marks its language", () => {
  const { LegalPage, LegalLinks } = loadComponent("../components/Legal.tsx");
  const body = renderToStaticMarkup(createElement(LegalPage, { kind: "privacy" }));
  assert.ok(body.includes("Документ доступен на английском языке."));
  assert.ok(body.includes('<article lang="en"><h1'));
  assert.match(body, /href="\/terms"[^>]*>Условия использования/);
  const footer = renderToStaticMarkup(createElement(LegalLinks));
  assert.match(footer, /href="\/privacy"[^>]*>Политика конфиденциальности/);
});

test("Russian support attachments have translated upload and download labels", () => {
  const { SupportFilePicker, SupportFiles } = loadComponent("../components/SupportAttachments.tsx");
  const picker = renderToStaticMarkup(createElement(SupportFilePicker));
  assert.ok(picker.includes("Вложения"));
  assert.ok(picker.includes("Максимум 2 МиБ на файл"));
  const files = renderToStaticMarkup(createElement(SupportFiles, {
    ticketId: 3,
    files: [{ id: 1, filename: "demo.log" }],
  }));
  assert.ok(files.includes('aria-label="Скачать demo.log"'));
});

test("Turkish legal navigation labels the English fallback and marks its language", () => {
  const { LegalPage, LegalLinks } = loadComponent("../components/Legal.tsx", "tr");
  const body = renderToStaticMarkup(createElement(LegalPage, { kind: "privacy" }));
  assert.ok(body.includes("Bu belge İngilizce olarak sunulmaktadır."));
  assert.ok(body.includes('<article lang="en"><h1'));
  assert.match(body, /href="\/terms"[^>]*>Kullanım koşulları/);
  const footer = renderToStaticMarkup(createElement(LegalLinks));
  assert.match(footer, /href="\/privacy"[^>]*>Gizlilik politikası/);
});

test("Turkish support attachments have translated upload and download labels", () => {
  const { SupportFilePicker, SupportFiles } = loadComponent("../components/SupportAttachments.tsx", "tr");
  const picker = renderToStaticMarkup(createElement(SupportFilePicker));
  assert.ok(picker.includes("Ekler"));
  assert.ok(picker.includes("Her dosya en fazla 2 MiB olabilir."));
  const files = renderToStaticMarkup(createElement(SupportFiles, {
    ticketId: 3,
    files: [{ id: 1, filename: "demo.log" }],
  }));
  assert.ok(files.includes('aria-label="İndir demo.log"'));
});

function mockLanguageProvider({ savedLanguage = null, browserLanguages = [] } = {}) {
  const source = readFileSync(require.resolve("../lib/i18n.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const evaluate = compileFunction(outputText, ["require", "exports", "window", "navigator", "document"]);
  const catalogs = {
    ru: require("../lib/locales/ru.ts").ru,
    tr: require("../lib/locales/tr.ts").tr,
  };
  const saved = [], writes = [], state = [], refs = [];
  let stateIndex, refIndex, loads = 0, token = "original";
  const pending = [];
  const effects = [];
  const exports = {};
  evaluate((id) => {
    if (id === "react") return {
      createContext: () => ({ Provider: "provider" }),
      useState: (initial) => {
        const index = stateIndex++;
        state[index] ??= initial;
        return [state[index], (value) => { state[index] = value; }];
      },
      useRef: (initial) => refs[refIndex++] ??= { current: initial },
      useEffect: (effect) => { effects.push(effect); },
      useCallback: (fn) => fn,
    };
    if (id === "./locale") return require("../lib/locale.ts");
    if (id === "./sessionToken") return { getToken: () => token };
    if (id === "./api") return { updateMe: async (...args) => { writes.push(args); return args[0]; } };
    if (id === "./locales/ru" || id === "./locales/tr") {
      loads++;
      const language = id.split("/").at(-1);
      return new Promise((resolve, reject) => pending.push({
        language,
        complete: () => resolve({ [language]: catalogs[language] }),
        fail: () => reject(new Error("Could not load chunk")),
      }));
    }
    return require(id);
  }, exports, {
    localStorage: { getItem: () => savedLanguage, setItem: (key, value) => saved.push([key, value]) },
  }, { languages: browserLanguages }, { documentElement: {} });

  const render = () => {
    stateIndex = 0;
    refIndex = 0;
    return exports.LangProvider({ children: null }).props.value;
  };
  return { render, effects, pending, saved, writes, loads: () => loads, setToken(value) { token = value; } };
}

const defer = () => new Promise((resolve) => setImmediate(resolve));

test("Russian catalog loads on demand, tolerates stale loads and retries after failure", async () => {
  const { render, pending, saved, writes, loads, setToken } = mockLanguageProvider();
  assert.equal(render().lang, "en");
  assert.equal(loads(), 0);
  render().setLang("ru");
  await defer();
  assert.equal(render().lang, "en");
  assert.equal(render().requested, "ru");
  assert.equal(loads(), 1);
  render().setLang("uz");
  pending.shift().complete();
  await defer();
  assert.equal(render().lang, "uz");
  render().setLang("ru");
  await defer();
  pending.shift().fail();
  await defer();
  assert.equal(render().lang, "uz");
  assert.equal(render().requested, "ru");
  assert.equal(render().loadFailed, true);
  assert.deepEqual(saved.map(([, lang]) => lang), ["uz"]);

  render().setLang("ru");
  await defer();
  setToken("new");
  pending.shift().complete();
  await defer();
  const russian = render();
  assert.equal(russian.lang, "ru");
  assert.equal(russian.loadFailed, false);
  assert.equal(russian.t("nav.shortMatches"), "Матчи");
  assert.deepEqual(saved.map(([, lang]) => lang), ["uz", "ru"]);
  assert.deepEqual(writes, [[{ language: "uz" }, "original"]]);
  assert.equal(await russian.saveAccountLanguage(), "saved");
  assert.deepEqual(writes, [[{ language: "uz" }, "original"], [{ language: "ru" }, "new"]]);
  const staleSave = russian.saveAccountLanguage();
  setToken("another");
  assert.equal(await staleSave, "stale");
  assert.equal(writes.length, 2);
});


test("Turkish saved choice overrides the browser and can be saved unchanged to the account", async () => {
  const { render, effects, pending, saved, writes, loads } = mockLanguageProvider({
    savedLanguage: "tr-TR",
    browserLanguages: ["ru-RU"],
  });
  assert.equal(render().lang, "en");
  assert.equal(loads(), 0);
  effects[0]();
  await defer();
  assert.equal(pending[0].language, "tr");
  pending.shift().complete();
  await defer();
  assert.equal(render().lang, "tr");
  assert.equal(render().t("nav.shortMatches"), "Maçlar");
  assert.deepEqual(writes, []);
  assert.equal(await render().saveAccountLanguage(), "saved");
  assert.deepEqual(saved.map(([, language]) => language), ["tr"]);
  assert.deepEqual(writes, [[{ language: "tr" }, "original"]]);
});

test("a stale Turkish chunk cannot replace a newer Russian selection and Turkish retries after failure", async () => {
  const { render, pending, saved, writes, loads } = mockLanguageProvider();
  assert.equal(render().lang, "en");
  assert.equal(loads(), 0);
  render().setLang("tr");
  render().setLang("ru");
  await defer();
  const [turkish, russian] = pending.splice(0);
  assert.equal(turkish.language, "tr");
  assert.equal(russian.language, "ru");
  russian.complete();
  await defer();
  turkish.complete();
  await defer();
  assert.equal(render().lang, "ru");
  assert.deepEqual(saved.map(([, language]) => language), ["ru"]);

  render().setLang("tr");
  await defer();
  pending.shift().fail();
  await defer();
  assert.equal(render().loadFailed, true);
  assert.equal(render().lang, "ru");
  assert.equal(render().requested, "tr");

  render().setLang(render().requested);
  await defer();
  pending.shift().complete();
  await defer();
  assert.equal(render().lang, "tr");
  assert.equal(render().loadFailed, false);
  assert.deepEqual(saved.map(([, language]) => language), ["ru", "tr"]);
  assert.deepEqual(writes, [[{ language: "ru" }, "original"], [{ language: "tr" }, "original"]]);
});
