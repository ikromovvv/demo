const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

function loadComponent(file) {
  const source = readFileSync(require.resolve(file), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const exports = {};
  compileFunction(outputText, ["require", "exports"])((id) => {
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang: "ru" }), LangSwitch: () => null };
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

test("Russian catalog loads on demand, tolerates stale loads and retries after failure", async () => {
  const source = readFileSync(require.resolve("../lib/i18n.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  const evaluate = compileFunction(outputText, ["require", "exports", "window"]);
  const catalog = require("../lib/locales/ru.ts").ru;
  const saved = [], writes = [], state = [], refs = [];
  let stateIndex, refIndex, loads = 0, token = "original";
  const pending = [];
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
      useEffect: () => {},
      useCallback: (fn) => fn,
    };
    if (id === "./locale") return require("../lib/locale.ts");
    if (id === "./sessionToken") return { getToken: () => token };
    if (id === "./api") return { updateMe: async (...args) => { writes.push(args); return args[0]; } };
    if (id === "./locales/ru") {
      loads++;
      return new Promise((resolve, reject) => pending.push({
        complete: () => resolve({ ru: catalog }),
        fail: () => reject(new Error("Could not load chunk")),
      }));
    }
    return require(id);
  }, exports, { localStorage: { setItem: (key, value) => saved.push([key, value]) } });

  const render = () => {
    stateIndex = 0;
    refIndex = 0;
    return exports.LangProvider({ children: null }).props.value;
  };
  const defer = () => new Promise((resolve) => setImmediate(resolve));
  assert.equal(render().lang, "en");
  assert.equal(loads, 0);
  render().setLang("ru");
  await defer();
  assert.equal(render().lang, "en");
  assert.equal(render().requested, "ru");
  assert.equal(loads, 1);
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
  token = "new";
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
  token = "another";
  assert.equal(await staleSave, "stale");
  assert.equal(writes.length, 2);
});
