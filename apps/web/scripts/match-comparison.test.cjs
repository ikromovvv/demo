const { test } = require("node:test");
const assert = require("node:assert/strict");
const {
  comparableRatingFormula, compareMatchTeams, comparisonTally, defaultMatchPair, faceitCompareError, faceitComparePath,
  friendLookup, matchPlayers, metricLeader, pairedBarWidths, playerTeam, publicCareer,
} = require("../lib/match-comparison.ts");

const player = (steamid, rating, kills = 0, row = {}) => ({
  steamid, rating, kills, rating_formula: "hltv_1_0", deaths: 3, assists: 0, ...row,
});
const t = { name: "A", players: ["me", "mate"], score: 13, start_side: "T" };
const ct = { name: "B", players: ["enemy", "enemy2"], score: 8, start_side: "CT" };
const match = {
  mine: { steamid: "me" }, rating_formula: "hltv_1_0", teams: [t, ct],
  players: [player("me", 0.8), player("mate", 1.7), player("enemy", 1.4), player("enemy2", 1.3, 25)],
};

test("new comparisons use the authenticated player and best recorded opponent", () => {
  assert.deepEqual(defaultMatchPair(match), ["me", "enemy"]);
  assert.deepEqual(defaultMatchPair({ ...match, mine: null }), ["mate", "enemy"]);
  assert.equal(defaultMatchPair({ ...match, players: [match.players[0]] }), null);
  const incompatible = { ...match, players: [...match.players.slice(0, 3), player("enemy2", 99, 25, { rating_formula: "other" })] };
  assert.deepEqual(defaultMatchPair(incompatible), ["me", "enemy2"]);
  assert.equal(comparableRatingFormula(match.players[0], incompatible.players[3], "hltv_1_0"), null);
  assert.equal(comparableRatingFormula(match.players[0], match.players[2]), "hltv_1_0");
});

test("team totals require assigned, disjoint rosters and preserve a known zero", () => {
  assert.deepEqual(compareMatchTeams(match.teams, match.players), [
    { team: t, rounds: 13, players: 2, kills: 0, deaths: 6, assists: 0 },
    { team: ct, rounds: 8, players: 2, kills: 25, deaths: 6, assists: 0 },
  ]);
  const ambiguous = [t, { ...ct, players: ["me", "enemy2"] }];
  assert.equal(playerTeam(ambiguous, "me"), undefined);
  for (const teams of [ambiguous, match.teams]) {
    const totals = compareMatchTeams(teams, [...match.players, player("sub", 0.7, 2)]);
    assert.deepEqual(totals.map(({ rounds, kills, deaths, assists }) => ({ rounds, kills, deaths, assists })), [
      { rounds: 13, kills: null, deaths: null, assists: null },
      { rounds: 8, kills: null, deaths: null, assists: null },
    ]);
  }
  assert.deepEqual(matchPlayers([match.players[0], match.players[0], player("", 1)]), [match.players[0]]);
});

test("paired bars share one scale and disappear if either metric is unknown", () => {
  assert.deepEqual(pairedBarWidths(11, 22), [50, 100]);
  assert.deepEqual(pairedBarWidths(0, 5), [0, 100]);
  assert.deepEqual(pairedBarWidths(0, 0), [0, 0]);
  assert.equal(pairedBarWidths(null, 4), null);
  assert.equal(pairedBarWidths(NaN, 4), null);
  assert.equal(pairedBarWidths(4, -1), null);
});

test("leader scores count comparable metrics, respect lower-is-better, and keep displayed ties", () => {
  const adr = { left: 54.3, right: 84.3, digits: 1, direction: "higher" };
  const deaths = { left: 16.8, right: 14.2, digits: 1, direction: "lower" };
  const assists = { left: 4.3, right: 4.1, digits: 1, direction: "higher" };
  const tie = { left: 1.214, right: 1.211, digits: 2, direction: "higher" };
  assert.equal(metricLeader(deaths), "right");
  assert.equal(metricLeader({ ...deaths, left: 0 }), "left");
  assert.equal(metricLeader(tie), "tie");
  assert.equal(metricLeader({ ...tie, left: 1.005, right: 1 }), "left");
  assert.deepEqual(comparisonTally([
    adr, deaths, assists, tie,
    { left: 71, right: 51 },
    { ...adr, comparable: false },
    { ...adr, right: null },
  ]), { left: 1, right: 2, tie: 1 });
});

test("career lookup prioritizes usernames and resolves only unambiguous friend nicknames", () => {
  const friends = [
    { username: "alice", name: "Fast Player" }, { username: "bob", name: "Second" },
    { username: "carol", name: "Second" }, { username: "dan", name: "bob" },
  ];
  assert.equal(friendLookup(" fast player ", friends), "alice");
  assert.equal(friendLookup("BOB", friends), "bob");
  assert.equal(friendLookup("Second", friends), null);
  assert.equal(friendLookup("public-player", friends), "public-player");
  assert.equal(friendLookup("   ", friends), null);
  const similar = [...friends, { username: "BOB", name: "Another player" }];
  assert.equal(friendLookup("BOB", similar), "BOB");
  assert.equal(friendLookup("Bob", similar), null);
});

test("career metrics require the target's stats permission and preserve known sample sizes", () => {
  const stats = { matches: 3, rating: 0, kd: null };
  assert.equal(publicCareer({ sections: { stats: false }, stats }), null);
  assert.equal(publicCareer({ sections: { stats: true }, stats: null }), null);
  assert.equal(publicCareer(null), null);
  assert.deepEqual(publicCareer({ sections: { stats: true }, stats }), stats);
});

test("FACEIT comparison encodes one nickname and makes left-only requests with an empty query", () => {
  assert.equal(faceitComparePath(""), "/faceit/compare?nickname=");
  assert.equal(faceitComparePath("  some+name&param=bad "), "/faceit/compare?nickname=some%2Bname%26param%3Dbad");
  assert.deepEqual([400, 404, 429, 503, undefined].map(faceitCompareError), [
    "invalid", "missing", "limited", "unavailable", "unavailable",
  ]);
});
