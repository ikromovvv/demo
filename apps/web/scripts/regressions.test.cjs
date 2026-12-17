const assert = require("node:assert/strict");
const { test } = require("node:test");
const config = require("../next.config.ts").default;
const { dashboardPlayer, loadDashboard } = require("../lib/dashboard.ts");
const { matchResult } = require("../lib/match-score.ts");

test("production requires a same-origin API and installs no development rewrites", (t) => {
  const key = "NEXT_PUBLIC_API_URL";
  const previous = process.env[key];
  t.after(() => {
    if (previous === undefined) delete process.env[key];
    else process.env[key] = previous;
  });

  delete process.env[key];
  const production = config("phase-production-build");
  assert.equal(production.env[key], "/api/v1");
  assert.equal(production.rewrites, undefined);

  for (const value of ["http://localhost:8000/api/v1", "//localhost/api/v1", "https://localhost/api/v1"]) {
    process.env[key] = value;
    assert.throws(() => config("phase-production-build"), /must be \/api\/v1/);
  }
});

test("development proxies API and media paths", async (t) => {
  const previous = process.env.API_PROXY_TARGET;
  process.env.API_PROXY_TARGET = "http://localhost:8000";
  t.after(() => {
    if (previous === undefined) delete process.env.API_PROXY_TARGET;
    else process.env.API_PROXY_TARGET = previous;
  });

  const dev = config("phase-development-server");
  assert.equal(dev.devIndicators, false); // Keep the mobile navigation unobstructed.
  const rewrites = await dev.rewrites();
  assert.deepEqual(rewrites.map((rule) => rule.destination), [
    "http://localhost:8000/api/v1/:path*",
    "http://localhost:8000/media/:path*",
  ]);
});

test("dashboard distinguishes signed-out, empty, and failing requests and can retry", async () => {
  const match = { id: "2" };
  const api = {
    getToken: () => "token",
    listMatches: async () => ({ results: [
      { id: 1, created_at: "2026-01-01" },
      { id: 2, created_at: "2026-01-02" },
    ] }),
    getMatch: async (id) => {
      assert.equal(id, "2");
      return match;
    },
    getMyStats: async () => ({ available: false }),
  };
  assert.deepEqual(await loadDashboard({ ...api, getToken: () => null }), { status: "signedOut" });
  assert.deepEqual(await loadDashboard({ ...api, listMatches: async () => ({ results: [] }) }), { status: "empty" });

  for (const endpoint of ["listMatches", "getMatch", "getMyStats"]) {
    const failing = { ...api, [endpoint]: async () => { throw new Error("HTTP 500"); } };
    assert.deepEqual(await loadDashboard(failing), { status: "error" });
  }
  assert.deepEqual(await loadDashboard(api), { status: "ready", match, stats: null });
});

test("personal dashboard requires an explicit unique identity", () => {
  const other = { steamid: "other", is_me: false };
  const own = { steamid: "me", is_me: true };
  assert.equal(dashboardPlayer({ players: [other] }), undefined);
  assert.equal(dashboardPlayer({ players: [] }), undefined);
  assert.equal(dashboardPlayer({ players: [other, own] }), own);
  assert.equal(dashboardPlayer({ players: [own, { ...other, is_me: true }] }), undefined);
});

test("a real draw is distinct from a loss and a missing match score", () => {
  const match = {
    teams: [{ players: ["me"], score: 12 }, { players: ["other"], score: 12 }],
    rounds: [],
    roundsPlayed: 24,
  };
  assert.deepEqual(matchResult(match, "me"), { mine: 12, theirs: 12, outcome: "draw" });
  assert.equal(matchResult(match, "unknown"), null);
  assert.equal(matchResult({ ...match, teams: [] }, "me"), null);
  const rounds = [
    { t_players: ["me"], ct_players: ["other"], winner: "CT" },
    { t_players: ["other"], ct_players: ["me"], winner: "T" },
  ];
  assert.deepEqual(matchResult({ teams: [], rounds, roundsPlayed: 2 }, "me"), {
    mine: 0, theirs: 2, outcome: "loss",
  });
  assert.equal(matchResult({ teams: [], rounds, roundsPlayed: 3 }, "me"), null);
});

const { DEFAULT_OPTIONS, clipCost, strongestRounds, withHud } = require("../lib/clipOptions.ts");

test("montage ranks each round by its strongest scored moment with deterministic ties", () => {
  const rounds = strongestRounds([
    { round: 1, score: 2 },
    { round: 2, score: 9 },
    { round: 5, score: 11 },
    { round: 1, score: 11 },
  ]);
  assert.deepEqual(rounds.map(({ round, score }) => [round, score]), [[1, 11], [5, 11], [2, 9]]);
});

test("tournament HUD disables game HUD and styles do not affect pricing", () => {
  const edited = withHud({ ...DEFAULT_OPTIONS, template: "pulse" }, "broadcast");
  assert.deepEqual([edited.hud, edited.broadcast_hud], [false, true]);
  assert.deepEqual([withHud(edited, "game").hud, withHud(edited, "game").broadcast_hud], [true, false]);
  for (const kind of ["moment", "round", "montage"]) {
    assert.equal(clipCost(kind, edited), clipCost(kind, DEFAULT_OPTIONS));
  }
});

test("Hype defaults to vertical with an optional beat, without changing the price", () => {
  const { normalizeClipOptions, withTemplate } = require("../lib/clipOptions.ts");
  const hype = withTemplate(DEFAULT_OPTIONS, "hype");
  assert.equal(hype.format, "9:16");
  assert.equal(hype.beat, true);
  for (const format of ["4:3", "4:3-stretched"]) {
    assert.equal(normalizeClipOptions({ ...DEFAULT_OPTIONS, format }).format, format);
    assert.equal(normalizeClipOptions({ ...hype, format }).format, "9:16");
  }
  const muted = normalizeClipOptions({ ...hype, beat: false });
  assert.equal(muted.format, "9:16");
  assert.equal(muted.beat, false);
  assert.equal(withTemplate(muted, "hype").beat, false);
  assert.equal(withTemplate(hype, "cinema").beat, false);
  assert.equal(clipCost("montage", hype), clipCost("montage", DEFAULT_OPTIONS));
});

test("cross-match selection preserves group order, deduplicates by match and round, and enforces the combined cap", () => {
  const { moveMontageSource, sourceRoundCount, toggleSourceRound } = require("../lib/montageSources.ts");
  const toggle = (sources, id, round) => toggleSourceRound(sources, id, round, 12);
  let sources = toggle([], 41, 3);
  sources = toggle(toggle(sources, 12, 3), 41, 1);
  assert.deepEqual(sources, [{ match_id: 41, rounds: [1, 3] }, { match_id: 12, rounds: [3] }]);
  assert.deepEqual(moveMontageSource(sources, 0, 1), [sources[1], sources[0]]);
  assert.equal(moveMontageSource(sources, 0, -1), sources);

  for (let round = 4; round <= 12; round++) sources = toggle(sources, 41, round);
  assert.equal(sourceRoundCount(sources), 12);
  assert.equal(toggle(sources, 13, 1), sources);
  sources = toggle(sources, 12, 3);
  assert.deepEqual(sources.map((entry) => entry.match_id), [41]);
  assert.equal(sourceRoundCount(sources), 11);
});

test("cross-match round picker displays only distinct parsed highlight rounds for the chosen player", () => {
  const { montageRounds } = require("../lib/montageSources.ts");
  const rounds = [{ number: 1 }, { number: 3 }, { number: 5 }];
  const highlights = [
    { player: "mine", round: 3 }, { player: "mine", round: 3 }, { player: "mine", round: 1 },
    { player: "other", round: 5 }, { player: "mine", round: 7 },
  ];
  assert.deepEqual(montageRounds({ rounds, highlights }, "mine"), [1, 3]);
});

test("montage quotes and confirmation post the same ordered payload with separate preview and quote fields", async (t) => {
  const { quoteMontage, requestClip } = require("../lib/api.ts");
  const { DEFAULT_OPTIONS, withTemplate } = require("../lib/clipOptions.ts");
  const bodies = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.ok(url.endsWith("/matches/91/clips"));
    assert.equal(init.method, "POST");
    const body = JSON.parse(init.body);
    bodies.push(body);
    return Response.json(body.preview ? { duration_s: 22.5, credit_cost: 0, quote: "server-quote" } : { id: 81 });
  });
  const input = {
    kind: "montage", steamid: "player", options: { ...DEFAULT_OPTIONS, format: "4:3-stretched", victim_pov: true },
    sources: [{ match_id: 91, rounds: [3] }, { match_id: 12, rounds: [3, 7] }],
  };
  const square = { ...input, options: withTemplate(input.options, "square") };
  for (const request of [input, square]) {
    const quote = await quoteMontage(request);
    assert.deepEqual(quote, { duration_s: 22.5, credit_cost: 0, quote: "server-quote" });
    await requestClip(String(request.sources[0].match_id), { ...request, quote: quote.quote });
  }
  assert.equal(square.options.format, "1:1");
  assert.deepEqual(bodies, [input, square].flatMap((request) => [{ ...request, preview: true }, { ...request, quote: "server-quote" }]));
});


test("victim POV adds two credits to each render kind", () => {
  for (const kind of ["moment", "round", "montage"]) {
    const options = { ...DEFAULT_OPTIONS, slowmo: true, priority: "fast" };
    assert.equal(clipCost(kind, { ...options, victim_pov: true }), clipCost(kind, options) + 2);
  }
});

test("weapon recording carries its filter and options, and fetching signed clips bypasses cache", async (t) => {
  const { listClips, requestClip } = require("../lib/api.ts");
  const body = {
    kind: "moment",
    steamid: "player",
    round_number: 3,
    weapon: "ak47",
    options: { ...DEFAULT_OPTIONS, format: "4:3-stretched", victim_pov: true },
  };
  const video = { id: 81, status: "ready", url: "/media/clip.mp4?signature=new" };
  const fetch = t.mock.method(globalThis, "fetch", async (url, init) => {
    assert.ok(url.endsWith("/matches/91/clips"));
    if (init.method === "POST") {
      assert.deepEqual(JSON.parse(init.body), body);
      return Response.json({ id: video.id });
    }
    assert.equal(init.cache, "no-store");
    return Response.json([video]);
  });

  assert.deepEqual(await requestClip("91", body), { id: video.id });
  assert.deepEqual(await listClips("91"), [video]);
  assert.equal(fetch.mock.callCount(), 2);
});


test("render requests and montage previews preserve API option validation messages", async (t) => {
  const { quoteMontage, requestClip } = require("../lib/api.ts");
  const rejection = "victim_pov must be true or false.";
  t.mock.method(globalThis, "fetch", async (_url, init) => {
    const { preview } = JSON.parse(init.body);
    return Response.json({ options: preview ? [rejection] : rejection }, { status: 400 });
  });
  const options = { ...DEFAULT_OPTIONS, victim_pov: "invalid" };
  await assert.rejects(requestClip("91", { kind: "round", steamid: "player", round_number: 3, options }), {
    message: rejection,
    status: 400,
  });
  await assert.rejects(quoteMontage({
    kind: "montage", steamid: "player", options,
    sources: [{ match_id: 91, rounds: [3] }, { match_id: 12, rounds: [7] }],
  }), {
    message: rejection,
    status: 400,
  });
});

test("Square fixes 1:1 while each flexible template keeps it optional and Hype stays vertical", () => {
  const { normalizeClipOptions, withTemplate, DEFAULT_OPTIONS, clipCost } = require("../lib/clipOptions.ts");
  const square = withTemplate({ ...DEFAULT_OPTIONS, format: "4:3-stretched" }, "square");
  assert.equal(square.format, "1:1");
  assert.equal(square.beat, false);
  assert.equal(clipCost("montage", square), clipCost("montage", DEFAULT_OPTIONS));
  assert.equal(normalizeClipOptions({ ...square, format: "9:16" }).format, "1:1");
  assert.equal(withTemplate(square, "hype").format, "9:16");
  for (const template of ["classic", "pulse", "cinema"]) {
    assert.equal(normalizeClipOptions({ ...DEFAULT_OPTIONS, template, format: "1:1" }).format, "1:1");
    assert.equal(normalizeClipOptions({ ...DEFAULT_OPTIONS, template, format: "4:3" }).format, "4:3");
  }
});
