import assert from "node:assert/strict";
import { test } from "node:test";
import type { TFixture } from "./api.ts";
import { parseTournamentScore, tournamentList, tournamentResultPath, tournamentScoreActions } from "./tournamentScores.ts";

const fixture: TFixture = {
  id: 2, bye: false, void: false, a: { id: 4, name: "A" }, b: { id: 5, name: "B" },
  winner: null, score_status: "none", my_side: "a",
};

test("tournament score accepts strict non-tied integers in fixture order", () => {
  assert.deepEqual(parseTournamentScore("0", "99"), { score_a: 0, score_b: 99 });
  for (const value of ["", " ", " 2", "+2", "-1", "2.0", "2e0", "100", "2\n", "٢"]) {
    assert.equal(parseTournamentScore(value, "13"), null);
  }
  assert.equal(parseTournamentScore("01", "1"), null);
});

test("only opponents can answer a pending report and only the organiser resolves a dispute", () => {
  const pending = { ...fixture, score_status: "pending" as const, reported_by: "a" as const };
  assert.equal(tournamentScoreActions(pending, "team", true, false).report, false);
  assert.equal(tournamentScoreActions({ ...pending, my_side: "b" }, "team", true, false).report, true);
  assert.deepEqual(tournamentScoreActions({ ...pending, score_status: "disputed" }, "team", true, true), {
    report: false, resolve: true, clear: true, legacy: false,
  });
  assert.equal(tournamentScoreActions({ ...pending, winner: 4 }, "team", true, true).resolve, false);
  assert.equal(tournamentScoreActions({ ...fixture, my_side: null }, "team", true, false).report, false);
  assert.equal(tournamentScoreActions(fixture, "team", false, true).report, false);
});

test("team creation requires an explicit API capability and legacy solo can still report a winner", () => {
  const legacy = { ...fixture, score_status: undefined, my_side: undefined };
  assert.equal(tournamentList([]).teamEnabled, false);
  assert.equal(tournamentList({ results: [], modes: ["solo", "team"] }).teamEnabled, true);
  assert.equal(tournamentList({ results: [], modes: ["solo"] }).teamEnabled, false);
  assert.deepEqual(tournamentScoreActions(legacy, undefined, true, true), { report: false, resolve: false, clear: false, legacy: true });
  assert.equal(tournamentScoreActions(legacy, "team", true, true).legacy, false);
});

test("clearing reports never uses the winner undo route", () => {
  assert.equal(tournamentResultPath(3, 7, "clear"), "/tournaments/3/fixtures/7/result?reports=1");
  assert.equal(tournamentResultPath(3, 7, "undo"), "/tournaments/3/fixtures/7/result");
});
