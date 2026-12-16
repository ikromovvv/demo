const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chooseCoachRound, coachEventTime, coachTimeFormat } = require("../lib/roundCoach.ts");

const recorded = { kind: "kill", tick: 512, seconds: 0 };
const noEvidence = { round: 1, events: [], review: "insufficient" };
const withEvidence = { round: 3, events: [recorded], review: "review" };

test("coach selects the first round with evidence unless a specific round is selected", () => {
  assert.equal(chooseCoachRound([noEvidence, withEvidence], null), withEvidence);
  assert.equal(chooseCoachRound([noEvidence, withEvidence], 1), noEvidence);
  assert.equal(chooseCoachRound([noEvidence, withEvidence], 42), withEvidence);
  assert.equal(chooseCoachRound([noEvidence], null), noEvidence);
});

test("old or empty coach responses have no round to display", () => {
  assert.equal(chooseCoachRound(undefined, null), undefined);
  assert.equal(chooseCoachRound([], null), undefined);
});

test("event time preserves zero seconds and falls back to the recorded tick", () => {
  const number = coachTimeFormat("en");
  assert.deepEqual(coachEventTime(recorded, number), { key: "coach.round.seconds", n: "0" });
  assert.deepEqual(coachEventTime({ ...recorded, seconds: 12.345 }, number), { key: "coach.round.seconds", n: "12.35" });
  assert.deepEqual(coachEventTime({ ...recorded, seconds: 1 / 64 }, number), { key: "coach.round.seconds", n: "0.02" });
  for (const seconds of [null, -1, Infinity, NaN]) {
    assert.deepEqual(coachEventTime({ ...recorded, seconds }, number), { key: "coach.round.tick", n: "512" });
  }
});
