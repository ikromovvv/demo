const assert = require("node:assert/strict");
const { test } = require("node:test");
const { personalRecords } = require("../lib/personal-records.ts");

test("records use only the signed-in player's stats and keep genuine zeroes", () => {
  const selected = personalRecords([
    { id: 1, mine: null, top_highlights: { ace: 99 } },
    { id: 2, mine: { kills: 12, deaths: 0, assists: 0, rating: null } },
    { id: 3, mine: { kills: 4, deaths: 2, assists: 0, rating: 0 } },
    { id: 2, mine: { kills: 100, deaths: 1, assists: 0, rating: null } },
  ]);
  assert.deepEqual(selected.played.map((match) => match.id), [2, 3]);
  assert.equal(selected.best.kills.value, 12);
  assert.equal(selected.best.assists.value, 0);
  assert.equal(selected.best.rating.value, 0);
  assert.equal(selected.best.kd.value, 2);
  assert.equal(selected.best.kd.match.id, 3);
});

test("no recorded value or undefined ratio stays unavailable", () => {
  const { best } = personalRecords([
    { id: 1, mine: { kills: 0, deaths: 0, assists: 0, rating: null } },
    { id: 2, mine: { kills: null, deaths: 1, assists: 0, rating: null } },
  ]);
  assert.equal(best.rating, undefined);
  assert.equal(best.kd, undefined);
});
