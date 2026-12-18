const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

const source = readFileSync(require.resolve("../app/(app)/analytics/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(`${source}\nexport { Trend };\n`, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const components = {};
compileFunction(outputText, ["require", "exports"])((name) => {
  if (name === "next/link") return { default: ({ prefetch, ...props }) => createElement("a", props) };
  if (name === "@/components/AppShell" || name === "@/lib/api" || name === "@/lib/faceit-stats") return {};
  if (name === "@/lib/data") return { mapLabel: (map) => map };
  if (name === "@/lib/i18n") return { useT: () => (key) => key };
  if (name === "@/lib/RegionalContext") return {
    useRegionalFormats: () => ({ number: (value, options) => new Intl.NumberFormat("en", options).format(value) }),
  };
  return require(name);
}, components);

const match = (match_id, rating) => ({
  match_id, rating, map: "de_mirage", result: "win", kills: 1, deaths: 0, assists: 0,
});
const render = (series) => renderToStaticMarkup(createElement(components.Trend, { series, field: "rating", label: "Rating" }));

test("a single known match has a linked point and keeps a real zero", () => {
  const chart = render([match(1, 0)]);
  assert.match(chart, /<circle cx="240" cy="56"/);
  assert.match(chart, /href="\/matches\/1"/);
  assert.match(chart, /0\.00/);
  const plot = chart.match(/<svg[^>]+role="group".*?<\/svg>/s)?.[0];
  assert.ok(plot);
  assert.doesNotMatch(plot, /<path |<line /);
});

test("missing metrics are labeled and do not join adjacent available matches", () => {
  const empty = render([match(1, null)]);
  assert.match(empty, /lb\.unavailable/);
  assert.doesNotMatch(empty, /<svg|\/matches\//);
  const chart = render([match(1, 0.75), match(2, null), match(3, 1.15)]);
  assert.match(chart, /d="M 16 96 M 464 16"/);
  assert.doesNotMatch(chart, /\/matches\/2/);
});
