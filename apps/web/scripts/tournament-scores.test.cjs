const assert = require("node:assert/strict");
const { test } = require("node:test");
const { canReportScore, parseFixtureScore, tournamentList } = require("../lib/tournamentScores.ts");

test("tournament scores accept zero but reject ties and non-integer inputs", () => {
  assert.deepEqual(parseFixtureScore("0", "99"), { score_a: 0, score_b: 99 });
  assert.deepEqual(parseFixtureScore("13", "7"), { score_a: 13, score_b: 7 });
  for (const value of ["", "1.5", "-1", "+5", "100", "3e1", " 2"]) {
    assert.equal(parseFixtureScore(value, "7"), null);
  }
  assert.equal(parseFixtureScore("03", "3"), null);
});

test("opponents can confirm or dispute a pending report", () => {
  assert.equal(canReportScore({ score_status: "none", my_side: "a" }), true);
  assert.equal(canReportScore({ score_status: "none", my_side: null }), false);
  assert.equal(canReportScore({ score_status: "pending", my_side: "b", reported_by: "a" }), true);
  assert.equal(canReportScore({ score_status: "pending", my_side: "a", reported_by: "a" }), false);
  assert.equal(canReportScore({ score_status: "disputed", my_side: "b", reported_by: "a" }), false);
  assert.equal(canReportScore({ my_side: "a" }), false);
});

test("team creation requires server capability even when the list is empty", () => {
  assert.deepEqual(tournamentList([]), { rows: [], supportsTeams: false });
  assert.deepEqual(tournamentList({ results: [], modes: ["solo"] }), { rows: [], supportsTeams: false });
  assert.deepEqual(tournamentList({ results: [], modes: ["solo", "team"] }), { rows: [], supportsTeams: true });
});

test("tournament API keeps solo payloads compatible and sends team IDs and score resolution", async (t) => {
  const { API_URL, clearScoreReports, createTournament, joinTournament, listTournaments, reportResult, reportScore, undoResult } = require("../lib/api.ts");
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({}));
  await listTournaments(true);
  await createTournament("Solo meet", 8, "", "double");
  await createTournament("Team meet", 8, "", "single", 42);
  await joinTournament(7, 14);
  await reportScore(7, 8, { score_a: 7, score_b: 13 }, true);
  await reportResult(7, 8, 123);
  await undoResult(7, 8);
  await clearScoreReports(7, 8);
  const [[url], ...actions] = fetch.mock.calls.map(({ arguments: args }) => args);
  assert.equal(url, `${API_URL}/tournaments?modes=1&mine=1`);
  assert.deepEqual(actions.slice(0, -2).map(([, init]) => JSON.parse(init.body)), [
    { name: "Solo meet", max_players: 8, description: "", format: "double" },
    { name: "Team meet", max_players: 8, description: "", format: "single", mode: "team", team_id: 42 },
    { team_id: 14 },
    { score_a: 7, score_b: 13, resolve: true },
    { winner: 123 },
  ]);
  assert.equal(actions.at(-2)[0], `${API_URL}/tournaments/7/fixtures/8/result`);
  assert.equal(actions.at(-2)[1].method, "DELETE");
  assert.equal(actions.at(-1)[0], `${API_URL}/tournaments/7/fixtures/8/result?reports=1`);
  assert.equal(actions.at(-1)[1].method, "DELETE");
});
