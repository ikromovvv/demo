const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

function loadComponent(file, lang) {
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

const localizedCopy = {
  ru: {
    legalNotice: "Документ доступен на английском языке.",
    terms: "Условия использования",
    privacy: "Политика конфиденциальности",
    attachments: "Вложения",
    fileLimit: "Максимум 2 МиБ на файл",
    download: "Скачать",
  },
  tr: {
    legalNotice: "Bu belge İngilizce olarak sunulmaktadır.",
    terms: "Kullanım koşulları",
    privacy: "Gizlilik politikası",
    attachments: "Ekler",
    fileLimit: "Her dosya en fazla 2 MiB olabilir.",
    download: "İndir",
  },
  es: {
    legalNotice: "Este documento está disponible en inglés.",
    terms: "Condiciones de servicio",
    privacy: "Política de privacidad",
    attachments: "Archivos adjuntos",
    fileLimit: "El límite es de 2 MiB por archivo.",
    download: "Descargar",
  },
  pt: {
    legalNotice: "Este documento está disponível em inglês.",
    terms: "Termos de serviço",
    privacy: "Política de privacidade",
    attachments: "Anexos",
    fileLimit: "O limite é de 2 MiB por arquivo.",
    download: "Baixar",
  },
  de: {
    legalNotice: "Dieses Dokument ist auf Englisch verfügbar.",
    terms: "Nutzungsbedingungen",
    privacy: "Datenschutzerklärung",
    attachments: "Anhänge",
    fileLimit: "Maximal 2 MiB pro Datei.",
    download: "Herunterladen",
  },
  fr: {
    legalNotice: "Ce document est disponible en anglais.",
    terms: "Conditions d’utilisation",
    privacy: "Politique de confidentialité",
    attachments: "Pièces jointes",
    fileLimit: "Maximum 2 Mio par fichier.",
    download: "Télécharger",
  },
};

for (const [lang, copy] of Object.entries(localizedCopy)) {
  test(`${lang} legal navigation labels the English fallback and marks its language`, () => {
    const { LegalPage, LegalLinks } = loadComponent("../components/Legal.tsx", lang);
    const body = renderToStaticMarkup(createElement(LegalPage, { kind: "privacy" }));
    assert.ok(body.includes(copy.legalNotice));
    assert.ok(body.includes('<article lang="en"><h1'));
    assert.equal(body.match(/href="\/terms"[^>]*>([^<]+)/)?.[1], copy.terms);
    const footer = renderToStaticMarkup(createElement(LegalLinks));
    assert.equal(footer.match(/href="\/privacy"[^>]*>([^<]+)/)?.[1], copy.privacy);
  });

  test(`${lang} support attachments have translated upload and download labels`, () => {
    const { SupportFilePicker, SupportFiles } = loadComponent("../components/SupportAttachments.tsx", lang);
    const picker = renderToStaticMarkup(createElement(SupportFilePicker));
    assert.ok(picker.includes(copy.attachments));
    assert.ok(picker.includes(copy.fileLimit));
    const files = renderToStaticMarkup(createElement(SupportFiles, {
      ticketId: 3,
      files: [{ id: 1, filename: "demo.log" }],
    }));
    assert.ok(files.includes(`aria-label="${copy.download} demo.log"`));
  });
}

function mockLanguageProvider({ savedLanguage = null, browserLanguages = [] } = {}) {
  const source = readFileSync(require.resolve("../lib/i18n.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const evaluate = compileFunction(outputText, ["require", "exports", "window", "navigator", "document"]);
  const catalogs = {
    ru: require("../lib/locales/ru.ts").ru,
    tr: require("../lib/locales/tr.ts").tr,
    es: require("../lib/locales/es.ts").es,
    pt: require("../lib/locales/pt.ts").pt,
    de: require("../lib/locales/de.ts").de,
    fr: require("../lib/locales/fr.ts").fr,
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
    const language = id.startsWith("./locales/") && id.slice("./locales/".length);
    if (language && Object.hasOwn(catalogs, language)) {
      loads++;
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

const matchesLabels = [
  ["tr", "tr-TR", "Maçlar"],
  ["es", "es-MX", "Partidas"],
  ["pt", "pt-BR", "Partidas"],
  ["de", "de-AT", "Matches"],
  ["fr", "fr-CA", "Parties"],
];

for (const [lang, tag, matches] of matchesLabels) {
  for (const source of ["saved", "browser"]) {
    test(`${lang} ${source} choice loads and can be saved unchanged to the account`, async () => {
      const { render, effects, pending, saved, writes, loads } = mockLanguageProvider({
        savedLanguage: source === "saved" ? tag : null,
        browserLanguages: source === "saved" ? ["ru-RU"] : [tag, "ru-RU"],
      });
      assert.equal(render().lang, "en");
      assert.equal(loads(), 0);
      effects[0]();
      await defer();
      assert.equal(pending[0].language, lang);
      pending.shift().complete();
      await defer();
      assert.equal(render().lang, lang);
      assert.equal(render().t("nav.shortMatches"), matches);
      assert.deepEqual(writes, []);
      assert.equal(await render().saveAccountLanguage(), "saved");
      assert.deepEqual(saved.map(([, language]) => language), [lang]);
      assert.deepEqual(writes, [[{ language: lang }, "original"]]);
    });
  }

  test(`a stale ${lang} catalog cannot replace a newer Russian selection and retries after failure`, async () => {
    const { render, pending, saved, writes, loads } = mockLanguageProvider();
    assert.equal(render().lang, "en");
    assert.equal(loads(), 0);
    render().setLang(lang);
    render().setLang("ru");
    await defer();
    const [stale, russian] = pending.splice(0);
    assert.equal(stale.language, lang);
    assert.equal(russian.language, "ru");
    russian.complete();
    await defer();
    stale.complete();
    await defer();
    assert.equal(render().lang, "ru");
    assert.deepEqual(saved.map(([, language]) => language), ["ru"]);

    render().setLang(lang);
    await defer();
    pending.shift().fail();
    await defer();
    assert.equal(render().loadFailed, true);
    assert.equal(render().lang, "ru");
    assert.equal(render().requested, lang);

    render().setLang(render().requested);
    await defer();
    pending.shift().complete();
    await defer();
    assert.equal(render().lang, lang);
    assert.equal(render().loadFailed, false);
    assert.deepEqual(saved.map(([, language]) => language), ["ru", lang]);
    assert.deepEqual(writes, [[{ language: "ru" }, "original"], [{ language: lang }, "original"]]);
  });
}
