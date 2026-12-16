import assert from "node:assert/strict";
import { test } from "node:test";
import { Api, ApiError, type Clip, type Demo } from "./api.ts";
import { demoState, waitForDemo } from "./demoStatus.ts";
import { adr, board, byDay, CLIP_DEFAULTS, clipCost, duration, isNewClip, mapLabel, primaryMomentClips, projector, radar, sampleAt, serverAddress, takeaways, score, show, trend } from "./logic.ts";

const teams = [{ name: "A", players: ["1", "2"], score: 13 }, { name: "B", players: ["3"], score: 8 }];

test("server address is normalised", () => {
  assert.equal(serverAddress("192.168.1.5:8000", true).base, "http://192.168.1.5:8000/api/v1");
  assert.equal(serverAddress("192.168.1.5:8000", false).base, "https://192.168.1.5:8000/api/v1");
  assert.equal(serverAddress(" https://demo.example/api/v1/ ").base, "https://demo.example/api/v1");
  assert.equal(serverAddress("HTTPS://demo.example/").base, "https://demo.example/api/v1");
  for (const bad of ["", "ftp://x", "http://a b", "http://user@evil.com", "http://x?y=1", "http://x#fragment",
    "http://localhost\\@evil.com", "http://10.0.0.256", "http://127.1", "http://0x7f000001", "http://127.0.0.01",
    "https://example.com:65536", "https://-example.com", "https://example..com", "https://[::1"])
    assert.equal(serverAddress(bad, true).error, "badServer", bad);
});

test("plain HTTP requires a development build and an explicitly local server", () => {
  for (const local of ["http://localhost:8000", "http://127.0.0.1", "http://[::1]", "http://192.168.0.9", "http://10.1.2.3", "http://172.20.0.1"]) {
    assert.ok(serverAddress(local, true).base, local);
    assert.equal(serverAddress(local, false).error, "httpsRequired", local);
  }
  for (const remote of ["http://demo.example", "http://demo.local", "http://172.32.0.1", "http://192.168.evil.com", "http://8.8.8.8"])
    assert.equal(serverAddress(remote, true).error, "httpsRequired", remote);
});

test("API rejects release HTTP before sending a password or token and allows HTTPS sign-in", async (t) => {
  const fetchCall = t.mock.method(globalThis, "fetch", async () => Response.json({ token: "issued" }));
  const http = "http://192.168.1.5:8000/api/v1";
  assert.throws(() => new Api(http).login("demo", "secret"), { code: "httpsRequired" });
  assert.throws(() => new Api(http, "stored-token").me(), { code: "httpsRequired" });
  assert.equal(fetchCall.mock.callCount(), 0);
  assert.deepEqual(await new Api("https://demo.example").login("demo", "secret"), { token: "issued" });
  const [url, request] = fetchCall.mock.calls[0].arguments;
  assert.equal(url, "https://demo.example/api/v1/auth/login");
  assert.equal(request.redirect, "error");
});

const demo = (status: string): Demo => ({ id: 1, original_name: "test.dem", status, error: "", match_id: null });

test("upload status distinguishes terminal and in-progress outcomes", async () => {
  const final = ["analyzed", "ready", "failed", "unavailable", "needs_attention"];
  for (const status of final) {
    const initial = demo(status);
    assert.equal(await waitForDemo(initial, async () => assert.fail("terminal state polled"), () => {}), initial);
  }
  assert.equal(new Set(final.map((status) => demoState(demo(status)).key)).size, final.length);
  const live = ["waiting", "downloaded", "parsing", "rendering", "ready"].map(demo);
  const seen: string[] = [];
  const latest = await waitForDemo(live.shift()!, async () => live.shift()!, (d) => seen.push(d.status), 1_000, 0);
  assert.deepEqual(seen, ["waiting", "downloaded", "parsing", "rendering"]);
  assert.equal(latest?.status, "ready");
  assert.throws(() => demoState(demo("unknown")), /Invalid demo status/);
});

test("upload polling stops at its deadline even if the server never responds", async () => {
  let signal: AbortSignal | undefined;
  const result = await waitForDemo(demo("waiting"), (_id, requestSignal) => {
    signal = requestSignal;
    return new Promise(() => {});
  }, () => {}, 30, 0);
  assert.equal(result, null);
  assert.equal(signal?.aborted, true);
});

test("upload polling reports an HTTP error independently from a failed demo", async () => {
  const error = new ApiError("Unavailable", 503);
  await assert.rejects(waitForDemo(demo("parsing"), async () => { throw error; }, () => {}, 1_000, 0), error);
});

test("score is read from my side", () => {
  assert.deepEqual(score(teams, "3"), { mine: 8, theirs: 13, won: false });
  assert.deepEqual(score(teams, "1"), { mine: 13, theirs: 8, won: true });
  assert.deepEqual(score(teams, null), { mine: 13, theirs: 8, won: null });
  assert.equal(score([], "1"), null);
});

test("scoreboard order, adr and blanks", () => {
  const row = (steamid: string, kills: number) => ({ steamid, name: steamid, kills, deaths: 5, assists: 0, damage: 1000, rounds: 21 });
  assert.deepEqual(board(teams, [row("1", 3), row("2", 9), row("3", 1)]).map((g) => g.rows.map((r) => r.steamid)), [["2", "1"], ["3"]]);
  assert.equal(adr(row("1", 1)), 47.6);
  assert.equal(adr({ ...row("1", 1), rounds: 0 }), null);
  assert.equal(show(null), "–");
  assert.equal(show(1.234, 2), "1.23");
});

test("map names, day groups and trend points", () => {
  assert.equal(mapLabel("de_mirage"), "Mirage");
  const m = (id: number, created_at: string) => ({ id, created_at, played_at: null });
  const groups = byDay([m(1, "2026-01-01T10:00:00"), m(2, "2026-01-02T09:00:00"), m(3, "2026-01-02T12:00:00")]);
  assert.deepEqual(groups.map((g) => [g.day, g.items.map((x) => x.id)]), [["02.01.2026", [3, 2]], ["01.01.2026", [1]]]);
  assert.deepEqual(trend([1, 3], 100, 50, 10), [{ x: 10, y: 40 }, { x: 90, y: 10 }]);
  assert.deepEqual(trend([2], 100, 50, 10), [{ x: 50, y: 40 }]);
});

test("takeaways, radar and replay maths", () => {
  const p = { kills: 20, rounds: 24, adr: 100, kast_pct: 80, hs_pct: 20, entry_success_pct: 25, opening_kills: 1, opening_deaths: 3, utility_damage: 0 };
  assert.deepEqual(takeaways(p, [p, { ...p, adr: 40 }]).map((x) => x.key), ["adr", "kast", "entryBad"]);
  assert.deepEqual(radar({ ...p, adr: 240, hs_pct: null }).map((a) => a.share), [1, 0.8, 0.25, 0, 0]);
  assert.deepEqual(projector([0, 0, 100, 100], 120, 10)(0, 0), [10, 110]);
  assert.deepEqual(sampleAt([[0, 0, 0, 100], [10, 20, 0, 0]], 16, 32), [5, 10, 0, 0]);
  assert.equal(sampleAt([null, null], 0, 32), null);
});

test("new video badge and duration", () => {
  const now = Date.parse("2026-12-16T12:00:00Z");
  assert.equal(isNewClip(1, "2026-12-16T10:00:00Z", new Set(), now), true);
  assert.equal(isNewClip(1, "2026-12-16T10:00:00Z", new Set([1]), now), false);
  assert.equal(isNewClip(2, "2026-12-13T10:00:00Z", new Set(), now), false);
  assert.equal(isNewClip(3, null, new Set(), now), false);
  assert.equal(duration(91.2), "1:31");
  assert.equal(duration(59.9), "1:00");
  assert.equal(duration(119.9), "2:00");
  assert.equal(duration(null), "");
});

test("clip price matches the server table", () => {
  assert.equal(clipCost("moment", CLIP_DEFAULTS), 3);
  assert.equal(clipCost("round", CLIP_DEFAULTS), 4);
  assert.equal(clipCost("moment", { ...CLIP_DEFAULTS, quality: "1440p", fps: 120, slowmo: true, priority: "fast" }), 13);
  assert.equal(clipCost("montage", { ...CLIP_DEFAULTS, victim_pov: true }), 7);
  assert.equal(clipCost("montage", { ...CLIP_DEFAULTS, victim_pov: true, quality: "1440p", fps: 120, slowmo: true, priority: "fast" }), 17);
});


test("ready moment versions stay available when the latest format is featured", () => {
  const moment: Clip = {
    id: 1, kind: "moment", round_number: 2, rounds: [2], steamid: "1", player_name: "Player", status: "ready",
    error: "", duration_s: 12, url: "/video/1", options: { format: "16:9" }, all_kills: false, poster: null, finished_at: null,
  };
  const alternate: Clip = { ...moment, id: 2, url: "/video/2", options: { format: "4:3" } };
  const queued: Clip = { ...moment, id: 3, status: "queued", url: null };
  const weaponReady: Clip = { ...moment, id: 4, url: "/video/4", options: { weapon: "awp" } };
  const weaponQueued: Clip = { ...queued, id: 5, options: { weapon: "awp" } };
  const versions = [queued, moment, alternate, weaponReady, weaponQueued];
  const primary = primaryMomentClips(versions, "1", new Set([2]));
  assert.equal(primary.get(2), alternate);
  assert.deepEqual(versions.filter(({ round_number, id }) => primary.get(round_number)?.id !== id), [queued, moment, weaponReady, weaponQueued]);
  for (const weaponClip of [weaponReady, weaponQueued]) {
    assert.equal(primaryMomentClips([weaponClip], "1", new Set([2])).size, 0);
  }
  assert.equal(primaryMomentClips(versions, "2", new Set([2])).size, 0);
});
