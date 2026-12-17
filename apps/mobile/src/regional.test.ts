import assert from "node:assert/strict";
import { test } from "node:test";
import { byDay } from "./logic.ts";
import type { Api, Me } from "./api.ts";
import { regionalFormats, regionalPatch, saveRegionalPreferences, validTimeZone, type RegionalPatch } from "./regional.ts";

const manual = { timezone_auto: false, timezone: "Asia/Tashkent", region: "US", hour_cycle: "h23" } as const;
const timestamp = "2026-12-16T22:00:00Z";

test("manual zone overrides detection and automatic mode follows the device zone", () => {
  assert.match(regionalFormats("en", manual, "UTC").dateTime(timestamp), /Dec 17.*03:00/);
  assert.match(regionalFormats("en", { ...manual, timezone_auto: true }, "UTC").dateTime(timestamp), /Dec 16.*22:00/);
  assert.match(regionalFormats("en", { ...manual, timezone_auto: true }, "Asia/Tashkent").dateTime(timestamp), /Dec 17.*03:00/);
  assert.match(regionalFormats("en", { ...manual, timezone: "UTC" }, "Asia/Tashkent").dateTime(timestamp), /Dec 16.*22:00/);
});

test("saved hour cycle works with DST and region controls number formatting", () => {
  const ny = { ...manual, timezone: "America/New_York" };
  const summer = "2026-07-01T22:00:00Z";
  const winter = "2026-01-01T22:00:00Z";
  assert.match(regionalFormats("en", ny).dateTime(summer), /18:00/);
  assert.match(regionalFormats("en", ny).dateTime(winter), /17:00/);
  assert.match(regionalFormats("en", { ...ny, hour_cycle: "h12" }).dateTime(summer), /6:00\s*PM/i);
  assert.equal(regionalFormats("en", { ...manual, region: "IN" }).number(1234567), "12,34,567");
});

test("Turkish formats local dates and numeric separators", () => {
  const istanbul = regionalFormats("tr", { ...manual, region: "TR", timezone: "Europe/Istanbul" }, "UTC");
  assert.match(istanbul.dateTime(timestamp), /17 Ara 2026.*01:00/);
  assert.equal(istanbul.date("2026-12-17T22:30:00Z"), "18 Ara 2026");
  assert.equal(istanbul.date("2026-12-17"), "17 Ara 2026");
  assert.equal(istanbul.number(1234.5), "1.234,5");
});

test("calendar dates preserve their day and invalid time zones fall back to UTC", () => {
  const la = regionalFormats("en", { ...manual, timezone: "America/Los_Angeles" });
  assert.match(la.dateTime("2026-12-17"), /Dec 17/);
  assert.match(la.date("2026-12-17T01:00:00Z"), /Dec 16/);
  assert.equal(validTimeZone("Mars/Base"), false);
  assert.equal(validTimeZone("+05:30"), false);
  assert.match(regionalFormats("en", { ...manual, timezone: "Mars/Base", region: "invalid" }).dateTime(timestamp), /Dec 16.*22:00/);
  assert.equal(la.date("invalid"), "—");
});

test("formatters handle unavailable Intl implementations", (context) => {
  const fail = () => { throw new Error("Intl unavailable"); };
  context.mock.method(Intl, "DateTimeFormat", fail);
  context.mock.method(Intl, "NumberFormat", fail);
  const format = regionalFormats("en", manual);
  assert.equal(format.dateTime(timestamp), "2026-12-16 22:00");
  assert.equal(format.number(1234), "1234");
});

test("regional PATCH keeps method and parameters and ignores a response after the session changes", async () => {
  const abort = new AbortController();
  const profile: Me = { id: 1, username: "player", ...manual };
  let credential: string | null = "first";
  let finish: (value: Me) => void = () => {};
  const deferred = new Promise<Me>((resolve) => { finish = resolve; });
  const calls: unknown[][] = [];
  const api: Pick<Api, "call" | "isCurrentToken"> = {
    isCurrentToken: (token, signal) => !!token && credential === token && !signal?.aborted,
    call: async <T>(...args: Parameters<Api["call"]>) => {
      calls.push(args);
      return await deferred as T;
    },
  };
  const pending = saveRegionalPreferences(api, credential, 1, manual, abort.signal);
  assert.deepEqual(calls, [["/auth/me", manual, "PATCH", abort.signal]]);
  credential = "replacement";
  finish(profile);
  assert.equal(await pending, null);
  assert.equal(await saveRegionalPreferences(api, "first", 1, manual, abort.signal), null);
  assert.equal(calls.length, 1);
  assert.equal(await saveRegionalPreferences(api, "replacement", 1, manual, abort.signal), profile);
  await assert.rejects(saveRegionalPreferences(api, "replacement", 2, manual, abort.signal), /Missing regional profile/);
  abort.abort();
  assert.equal(await saveRegionalPreferences(api, "replacement", 1, manual, abort.signal), null);
  assert.equal(calls.length, 3);
});

test("a stale device saves only edited fields and preserves a second device's changes", async () => {
  let server: Me = { id: 1, username: "player", ...manual, timezone: "America/Coyhaique" };
  const deviceA = { ...manual, timezone: "America/Coyhaique" };
  const deviceB = { ...deviceA };
  const sent: RegionalPatch[] = [];
  const makeApi = (credential: string): Pick<Api, "call" | "isCurrentToken"> => ({
    isCurrentToken: (token, signal) => token === credential && !signal?.aborted,
    async call<T>(path: string, body?: unknown, method?: string) {
      assert.equal(path, "/auth/me");
      assert.equal(method, "PATCH");
      const patch = body as RegionalPatch;
      sent.push(patch);
      server = { ...server, ...patch };
      return server as T;
    },
  });
  const signal = new AbortController().signal;
  const a = makeApi("device-a");
  const b = makeApi("device-b");
  const region = regionalPatch(deviceA, { ...deviceA, region: " uz " });
  const resultA = await saveRegionalPreferences(a, "device-a", 1, region, signal);
  assert.equal(resultA?.timezone, "America/Coyhaique");
  const zoneAndClock = regionalPatch(deviceB, { ...deviceB, timezone_auto: true, hour_cycle: "h12" });
  const resultB = await saveRegionalPreferences(b, "device-b", 1, zoneAndClock, signal);
  assert.deepEqual(sent, [{ region: "UZ" }, { hour_cycle: "h12", timezone_auto: true, timezone: "UTC" }]);
  assert.deepEqual(resultB, { id: 1, username: "player", region: "UZ", timezone: "UTC", timezone_auto: true, hour_cycle: "h12" });
  assert.deepEqual(regionalPatch(deviceA, { ...deviceA, hour_cycle: "h12" }), { hour_cycle: "h12" });
  assert.deepEqual(regionalPatch(deviceA, { ...deviceA, timezone: " Europe/Paris " }),
    { timezone_auto: false, timezone: "Europe/Paris" });
  assert.equal(await saveRegionalPreferences(a, "device-a", 1, regionalPatch(deviceA, deviceA), signal), null);
  assert.equal(sent.length, 2);
});


test("match groups and row times share the same manual time zone and hour cycle", () => {
  const format = regionalFormats("en", { ...manual, hour_cycle: "h12" }, "UTC");
  const late = { id: 1, played_at: "2026-12-17T22:30:00Z", created_at: "2026-12-19T00:00:00Z" };
  const early = { id: 2, played_at: null, created_at: "2026-12-17T16:00:00Z" };
  const groups = byDay([early, late], format.date);
  assert.deepEqual(groups, [
    { day: "Dec 18, 2026", items: [late] },
    { day: "Dec 17, 2026", items: [early] },
  ]);
  assert.match(format.time(late.played_at), /^03:30\s*AM$/i);
});

test("Spanish number separators follow the selected region", () => {
  assert.equal(regionalFormats("es", { ...manual, region: "ES" }).number(1.25), "1,25");
  assert.equal(regionalFormats("es", { ...manual, region: "MX" }).number(1.25), "1.25");
});

test("Portuguese, German and French honor selected regional number and date formatting", () => {
  for (const [lang, region, expected] of [
    ["pt", "BR", "1,25"], ["pt", "PT", "1,25"],
    ["de", "DE", "1,25"], ["de", "CH", "1.25"],
    ["fr", "FR", "1,25"], ["fr", "CA", "1,25"],
  ] as const) {
    const format = regionalFormats(lang, { ...manual, region });
    assert.equal(format.number(1.25), expected);
    assert.equal(format.date("2026-12-17"), new Intl.DateTimeFormat(`${lang}-${region}`, {
      dateStyle: "medium", timeZone: "UTC",
    }).format(new Date("2026-12-17")));
  }
});
