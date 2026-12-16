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
  const muted = normalizeClipOptions({ ...hype, beat: false, format: "16:9" });
  assert.equal(muted.format, "9:16");
  assert.equal(muted.beat, false);
  assert.equal(withTemplate(muted, "hype").beat, false);
  assert.equal(withTemplate(hype, "cinema").beat, false);
  assert.equal(clipCost("montage", hype), clipCost("montage", DEFAULT_OPTIONS));
});
