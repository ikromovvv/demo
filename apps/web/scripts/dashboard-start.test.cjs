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
    ["signedOut", "/login", "Your CS2 match analysis", "CS2 matchlaringiz tahlili", "Анализ ваших матчей CS2", "CS2 maçlarınızın analizi", "Análisis de tus partidas de CS2", "Análise das suas partidas de CS2", "Analyse deiner CS2-Matches", "Analyse de vos matchs CS2"],
    ["empty", "/matches", "Analyze your first match", "Birinchi matchingizni tahlil qiling", "Проанализируйте свой первый матч", "İlk maçınızı analiz edin", "Analiza tu primera partida", "Analise sua primeira partida", "Analysiere dein erstes Match", "Analysez votre premier match"],
    ["needsPlayer", "/settings#steam", "Check your player profile", "O‘yinchi profilingizni tekshiring", "Проверьте профиль игрока", "Oyuncu profilinizi kontrol edin", "Comprueba tu perfil de jugador", "Confira seu perfil de jogador", "Prüfe dein Spielerprofil", "Vérifiez votre profil de joueur"],
  ];
  for (const [state, href, en, uz, ru, tr, es, pt, de, fr] of scenarios) {
    for (const [lang, title] of [["en", en], ["uz", uz], ["ru", ru], ["tr", tr], ["es", es], ["pt", pt], ["de", de], ["fr", fr]]) {
      const html = renderStart(state, lang);
      assert.ok(html.includes(`>${title}</h1>`), `${state} has a heading in ${lang}`);
      assert.ok(html.includes(`href="${href}"`), `${state} links to ${href}`);
      assert.ok(html.includes('href="/matches/sample#studio"'));
      assert.ok(html.includes('data-testid="sample-preview"'));
    }
  }
});
