const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { createElement } = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const ts = require("typescript");

const source = readFileSync(require.resolve("../app/(app)/analytics/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(`${source}\nexport { Trend, DemoAnalytics, FaceitBoard, verifiedRank, seriesWinRate, faceitSummary, analyticsSource };\n`, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const components = {};
compileFunction(outputText, ["require", "exports"])((name) => {
  if (name === "next/link") return { default: ({ prefetch, ...props }) => createElement("a", props) };
  if (name === "@/components/AppShell" || name === "@/lib/api") return {};
  if (name === "@/lib/faceit-stats") return require("../lib/faceit-stats.ts");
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

test("account rank displays only reported values from the linked account", () => {
  assert.deepEqual(components.verifiedRank({ linked: true, level: 1, elo: 0 }), { level: 1, elo: 0 });
  for (const status of [{ linked: false, level: 5, elo: 1400 }, { linked: true, level: 0, elo: -1 }, { linked: true }]) {
    assert.deepEqual(components.verifiedRank(status), { level: null, elo: null });
  }
});

test("analyzed win rate ignores draws and unknown outcomes and every section link has a target", () => {
  const results = (...values) => values.map(result => ({ result }));
  assert.equal(components.seriesWinRate(results(null, "draw")), null);
  assert.equal(components.seriesWinRate(results("loss", "draw", "win", null)), 50);
  const agg = { matches: 1, clutch_attempts: 0, clutch_wins: 0 };
  const html = renderToStaticMarkup(createElement(components.DemoAnalytics, { view: {
    career: agg, series: [match(12, 1)], form: { last5: agg }, maps: [],
  } }));
  for (const target of ["form", "trend", "career", "maps"]) {
    assert.ok(html.includes(`href="#${target}"`));
    assert.ok(html.includes(`id="${target}"`));
  }
  assert.ok(html.includes('href="/matches/12"'));
});

test("the FACEIT filter keeps sparse entries, counts distinct games and links only a real demo", () => {
  const history = [
    { faceit_match_id: "a", map: "de_mirage", adr: 0, won: false, match_id: 8 },
    { faceit_match_id: "a", map: "de_mirage", adr: 0, won: false, match_id: 8 },
    { faceit_match_id: "b", map: "de_mirage", adr: null, won: null },
    { faceit_match_id: "c", map: "de_dust2", adr: 85, won: true },
  ];
  const map = "de_mirage";
  const summary = components.faceitSummary(history, map);
  assert.equal(summary.stats.matches, 2);
  assert.equal(summary.stats.results, 1);
  assert.equal(summary.stats.rate, 0);
  assert.equal(summary.adrMatches, 1);
  assert.equal(summary.adr, 0);
  assert.equal(components.faceitSummary([history[2]], map).adr, null);
  const html = renderToStaticMarkup(createElement(components.FaceitBoard, { history, map, summary, setMap() {} }));
  assert.equal(html.match(/href="\/matches\/8"/g)?.length, 1);
  assert.ok(html.includes('href="#recent"'));
  assert.ok(html.includes('id="recent"'));
});

test("linked accounts default to FACEIT only when demo analytics are confirmed empty", () => {
  const empty = { available: false };
  assert.equal(components.analyticsSource(null, true, empty), "faceit");
  assert.equal(components.analyticsSource("demo", true, empty), "demo");
  assert.equal(components.analyticsSource("faceit", false, empty), "demo");
  for (const data of ["loading", "error", "signin", { available: true }]) {
    assert.equal(components.analyticsSource(null, true, data), "demo");
  }
});
