const assert = require("node:assert/strict");
const { test } = require("node:test");
const { previewRounds, previewFrame } = require("../lib/round-preview.ts");
const sample = require("../data/sample-match.json");

test("sample timeline reveals each event at its tick and the result only at the end", () => {
  const round = previewRounds(sample, "player01")[2];
  assert.equal(previewFrame(round, 746).kills, 0);
  assert.equal(previewFrame(round, 747).kills, 1);
  assert.deepEqual(previewFrame(round, round.duration - 1).score, { wins: 2, losses: 0 });
  assert.deepEqual(previewFrame(round, round.duration), {
    score: { wins: 3, losses: 0 }, kills: 4, headshots: 1,
  });
});

test("unknown players and unscored rounds never gain a result", () => {
  const rounds = previewRounds(sample, "missing");
  assert.ok(rounds.every(r => !r.events.length && !r.after.wins && !r.after.losses));
  const round = { ...sample.rounds[0], winner: null };
  assert.deepEqual(previewRounds({ rounds: [round], kills: [] }, "player01")[0].after, { wins: 0, losses: 0 });
});
