const assert = require("node:assert/strict");
const { test } = require("node:test");
const {
  deviceTimeZone, matchDateOptions, normalizeRegion, regionalFormats, regionalPatch, regionalPreferences, saveRegionalPreferences, supportsRegionalSettings, validTimeZone,
} = require("../lib/regional.ts");

const time = (zone, hour_cycle = "h23") => regionalFormats("en", regionalPreferences({
  timezone: zone, timezone_auto: false, hour_cycle, region: "US",
}), "Asia/Tashkent");

test("automatic zone follows the device and manual UTC remains in place", () => {
  const instant = "2026-12-17T22:30:00Z";
  const date = { day: "numeric" };
  const auto = regionalFormats("en", regionalPreferences({ timezone_auto: true, timezone: "UTC" }), "Asia/Tashkent");
  const manual = regionalFormats("en", regionalPreferences({ timezone: "UTC" }), "Asia/Tashkent");
  assert.equal(auto.date(instant, date), "18");
  assert.equal(manual.date(instant, date), "17");
  assert.equal(time("America/Los_Angeles").date("2026-12-17", date), "17");
});

test("match group date and row time cross midnight in the selected zone", () => {
  const instant = "2026-12-17T22:30:00Z";
  const format = regionalFormats("en", regionalPreferences({
    timezone: "Asia/Tashkent", timezone_auto: false, hour_cycle: "h12", region: "US",
  }), "UTC");
  assert.equal(format.date(instant, matchDateOptions(format.locale)), "Dec 18, 2026");
  assert.match(format.date(instant, matchDateOptions(format.locale, true)), /^Dec 18, 2026, 03:30\sAM$/);
});

test("Uzbek match dates use numeric months and keep the selected timezone", () => {
  const format = regionalFormats("uz", regionalPreferences({
    timezone: "Asia/Tashkent", timezone_auto: false, hour_cycle: "h23", region: "UZ",
  }), "UTC");
  const instant = "2026-12-17T22:30:00Z";
  const day = format.date(instant, matchDateOptions(format.locale));
  const row = format.date(instant, matchDateOptions(format.locale, true));
  assert.match(day, /^18\D12\D2026$/);
  assert.ok(row.startsWith(day));
  assert.match(row, /03:30$/);
});

test("date and time reflect daylight saving and the chosen hour cycle", () => {
  const zone = "America/New_York";
  const options = { hour: "2-digit", minute: "2-digit" };
  assert.equal(time(zone).date("2026-01-01T18:00:00Z", options), "13:00");
  assert.equal(time(zone).date("2026-07-01T18:00:00Z", options), "14:00");
  assert.match(time(zone, "h12").date("2026-07-01T18:00:00Z", options), /^02:00\sPM$/);
});

test("normalizes region and formats currency with its explicit code", () => {
  assert.equal(normalizeRegion(" gb "), "GB");
  assert.equal(normalizeRegion(""), "");
  assert.equal(normalizeRegion("EN-GB"), null);
  assert.equal(normalizeRegion("u7"), null);
  const gb = regionalFormats("en", regionalPreferences({ region: "GB" }), "UTC");
  assert.equal(gb.number(1234.5, { style: "currency", currency: "USD" }), "US$1,234.50");
});

test("falls back when the device zone or an Intl option is invalid", () => {
  assert.equal(deviceTimeZone(() => { throw new Error("Unavailable"); }), "UTC");
  assert.equal(deviceTimeZone(() => "Nowhere/Country"), "UTC");
  assert.equal(validTimeZone("+05:00"), false);
  assert.equal(time("Nowhere/Country").date("2026-12-17T22:30:00Z", { hour: "numeric" }), "22");
  assert.equal(time("UTC").date("invalid"), "—");
  const bad = regionalFormats("?", regionalPreferences(), "UTC");
  assert.equal(bad.number(5, { style: "currency", currency: "USD" }), "USD 5");
  assert.equal(bad.date("2026-12-17T22:30:00Z"), "2026-12-17T22:30:00.000Z");
});

test("regional writes are pinned to their originating session and late results are ignored", async () => {
  const settings = regionalPreferences({ timezone: "Asia/Tashkent" });
  let token = "first";
  const read = () => token;
  let finish;
  let calls = 0;
  const update = (patch, authorization) => {
    assert.deepEqual(patch, settings);
    assert.equal(authorization, "first");
    calls++;
    return new Promise((resolve) => { finish = resolve; });
  };
  const pending = saveRegionalPreferences(settings, 1, read, update, "first");
  token = "second";
  finish({ id: 1 });
  assert.equal(await pending, null);
  assert.equal(await saveRegionalPreferences(settings, 1, read, update, "first"), null);
  assert.equal(calls, 1);
  assert.equal(await saveRegionalPreferences(settings, 1, read, async () => ({ id: 2 }), "second"), null);
  const profile = { id: 1, ...settings };
  assert.equal(await saveRegionalPreferences(settings, 1, read, async () => profile, "second"), profile);
});

test("two sessions save only their changed fields and retain a zone unknown to the browser", async () => {
  const initial = regionalPreferences({
    timezone: "Region/New_Zone", timezone_auto: false, region: "", hour_cycle: "auto",
  });
  assert.equal(initial.timezone, "Region/New_Zone");
  const first = regionalPatch(initial, { ...initial, timezone: "Asia/Tashkent" }).patch;
  const second = regionalPatch(initial, { ...initial, region: "gb", hour_cycle: "h23" }).patch;
  assert.deepEqual(first, { timezone: "Asia/Tashkent", timezone_auto: false });
  assert.deepEqual(second, { region: "GB", hour_cycle: "h23" });
  let server = { id: 1, ...initial };
  const update = async (patch) => (server = { ...server, ...patch });
  assert.ok(await saveRegionalPreferences(first, 1, () => "first", update, "first"));
  assert.ok(await saveRegionalPreferences(second, 1, () => "second", update, "second"));
  assert.equal(server.timezone, "Asia/Tashkent");
  assert.equal(server.region, "GB");
  assert.equal(server.hour_cycle, "h23");
  assert.deepEqual(regionalPatch(initial, { ...initial, timezone_auto: true }).patch, { timezone_auto: true, timezone: "UTC" });
});

test("an old API profile hides the regional settings and cannot acknowledge a save", async () => {
  const old = { id: 1, timezone: "UTC" };
  assert.equal(supportsRegionalSettings(old), false);
  assert.equal(supportsRegionalSettings({ id: 1, ...regionalPreferences(old) }), true);
  const read = () => "current";
  assert.equal(await saveRegionalPreferences({ region: "GB" }, 1, read, async () => old, "current"), null);
  assert.equal(await saveRegionalPreferences({ region: "GB" }, 1, read, async () => ({
    id: 1, timezone_auto: false, region: "US",
  }), "current"), null);
});

test("regional form rebases a stale draft on the confirmed response", async () => {
  const { readFileSync } = require("node:fs");
  const { compileFunction } = require("node:vm");
  const { Children, isValidElement } = require("react");
  const ts = require("typescript");
  const regional = require("../lib/regional.ts");
  const source = readFileSync(require.resolve("../components/RegionalSettings.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const exports = {};
  const values = [];
  const patches = [];
  let slot = 0;
  const stale = regionalPreferences({ timezone: "UTC", timezone_auto: false, region: "", hour_cycle: "auto" });
  const current = { ...stale, timezone: "Asia/Tashkent", region: "GB", hour_cycle: "h23" };
  compileFunction(outputText, ["require", "exports"])((id) => {
    if (id === "react") return { useState(initial) {
      const index = slot++;
      if (!(index in values)) values[index] = typeof initial === "function" ? initial() : initial;
      return [values[index], (value) => {
        values[index] = typeof value === "function" ? value(values[index]) : value;
      }];
    } };
    if (id === "./AppShell") return { useAccount: () => ({
      profile: { id: 1, ...stale },
      sessionEpoch: 0,
      updateRegion: async (patch) => { patches.push(patch); return current; },
    }) };
    if (id === "@/lib/i18n") return { useT: () => (key) => key };
    if (id === "@/lib/regional") return regional;
    return require(id);
  }, exports);
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  const render = () => {
    slot = 0;
    const outer = exports.RegionalSettings();
    return nodes(outer.type(outer.props));
  };

  render().find((node) => node.type === "input" && node.props.placeholder === "UZ")
    .props.onChange({ target: { value: "gb" } });
  await render().find((node) => node.type === "form").props.onSubmit({ preventDefault() {} });
  const saved = render();
  assert.equal(saved.find((node) => node.type === "input" && node.props.list === "regional-zones").props.value, "Asia/Tashkent");
  assert.equal(saved.find((node) => node.type === "select").props.value, "h23");
  assert.equal(saved.find((node) => node.type === "input" && node.props.placeholder === "UZ").props.value, "GB");
  await saved.find((node) => node.type === "form").props.onSubmit({ preventDefault() {} });
  assert.deepEqual(patches, [{ region: "GB" }]);
});

test("Spanish player and weapon dates follow the selected zone and preserve calendar dates", () => {
  const mexico = regionalFormats("es", regionalPreferences({
    timezone: "America/Mexico_City", timezone_auto: false, region: "MX",
  }), "UTC");
  const spain = regionalFormats("es", regionalPreferences({
    timezone: "Europe/Madrid", timezone_auto: false, region: "ES",
  }), "UTC");
  const instant = "2026-12-18T01:00:00Z";
  const options = { dateStyle: "medium" };
  assert.equal(mexico.date(instant, options), mexico.date("2026-12-17", options));
  assert.equal(spain.date(instant, options), spain.date("2026-12-18", options));
  assert.equal(mexico.date("2026-12-18", { day: "numeric" }), "18");
  const rating = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
  assert.equal(mexico.number(1.2, rating), "1.20");
  assert.equal(spain.number(1.2, rating), "1,20");
});

test("regional number formats keep precision and currency isolated across repeated rows", () => {
  const format = time("UTC");
  for (let repeat = 0; repeat < 2; repeat++) {
    for (let digits = 0; digits <= 10; digits++) {
      const options = { minimumFractionDigits: digits, maximumFractionDigits: digits };
      assert.equal(format.number(1.25, options), new Intl.NumberFormat("en-US", options).format(1.25));
    }
    assert.equal(format.number(1.25, { style: "currency", currency: "USD" }), "$1.25");
    assert.equal(format.number(1.25, { style: "currency", currency: "EUR" }), "€1.25");
    assert.equal(format.number(1.25), "1.25");
  }
});
