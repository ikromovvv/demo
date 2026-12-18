const { test } = require("node:test");
const assert = require("node:assert/strict");
const { faceitStats } = require("../lib/faceit-stats.ts");

test("FACEIT aggregates use known results, paired kills and deaths, and unique matches", () => {
  const a = {faceit_match_id: "a", kills: 10, deaths: 19, assists: 7, won: true};
  const stats = faceitStats([a, a, {faceit_match_id: "b", kills: 8, deaths: null, won: null},
    {faceit_match_id: "c", kills: 5, deaths: 1, assists: 0, won: false}]);
  assert.equal(stats.matches, 3);
  assert.equal(stats.rate, 50);
  assert.equal(stats.kd, 0.75);
  assert.deepEqual(stats.kda, [15,20,7]);
});
test("no inferred results or infinite ratios", () => {
  assert.equal(faceitStats([{faceit_match_id: "a", kills: 4, deaths: 0}]).kd, null);
  assert.equal(faceitStats([]).rate, null);
  assert.deepEqual(faceitStats([]).kda, [null,null,null]);
});
