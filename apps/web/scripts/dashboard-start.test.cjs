const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

const source = readFileSync(require.resolve("../app/(app)/dashboard/DashboardStart.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const evaluate = compileFunction(outputText, ["require", "exports"]);

function renderStart(state, lang) {
  const exports = {};
  evaluate((id) => {
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang, t: (key) => key }) };
    if (id === "@/components/MatchPreview") {
      return { MatchPreview: () => createElement("div", { "data-testid": "sample-preview" }) };
    }
    return require(id);
  }, exports);
  return renderToStaticMarkup(createElement(exports.DashboardStart, { state }));
}

test("dashboard onboarding offers the right primary action and a public studio preview", () => {
  const scenarios = [
    ["signedOut", "/login", "Your CS2 match analysis", "CS2 matchlaringiz tahlili", "Анализ ваших матчей CS2", "CS2 maçlarınızın analizi"],
    ["empty", "/matches", "Analyze your first match", "Birinchi matchingizni tahlil qiling", "Проанализируйте свой первый матч", "İlk maçınızı analiz edin"],
    ["needsPlayer", "/settings#steam", "Check your player profile", "O‘yinchi profilingizni tekshiring", "Проверьте профиль игрока", "Oyuncu profilinizi kontrol edin"],
  ];
  for (const [state, href, en, uz, ru, tr] of scenarios) {
    for (const [lang, title] of [["en", en], ["uz", uz], ["ru", ru], ["tr", tr]]) {
      const html = renderStart(state, lang);
      assert.ok(html.includes(`>${title}</h1>`), `${state} has a heading in ${lang}`);
      assert.ok(html.includes(`href="${href}"`), `${state} links to ${href}`);
      assert.ok(html.includes('href="/matches/sample#studio"'));
      assert.ok(html.includes('data-testid="sample-preview"'));
    }
  }
});
