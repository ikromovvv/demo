import type { TBrief, TFixture, TMode } from "./api.ts";

export function parseTournamentScore(a: string, b: string) {
  if (!/^[0-9]{1,2}$/.test(a) || !/^[0-9]{1,2}$/.test(b)) return null;
  const score_a = Number(a);
  const score_b = Number(b);
  return score_a === score_b ? null : { score_a, score_b };
}

export function tournamentScoreActions(fixture: TFixture, mode: TMode | undefined, running: boolean, organiser: boolean) {
  const { a, b, bye, void: vacant, winner, score_status: status, my_side, reported_by } = fixture;
  const ready = running && !bye && !vacant && winner === null && !!a && !!b;
  return {
    report: ready && !!my_side && (status === "none" || (status === "pending" && my_side !== reported_by)),
    resolve: ready && organiser && (status === "none" || status === "pending" || status === "disputed"),
    clear: ready && organiser && (status === "pending" || status === "disputed"),
    legacy: ready && organiser && !status && mode !== "team",
  };
}

export type TournamentList = TBrief[] | { results: TBrief[]; modes: TMode[] };

export function tournamentList(response: TournamentList) {
  return Array.isArray(response)
    ? { rows: response, teamEnabled: false }
    : { rows: response.results, teamEnabled: response.modes.includes("team") };
}

export function tournamentResultPath(tournamentId: number, fixtureId: number, action: "clear" | "undo") {
  const base = `/tournaments/${tournamentId}/fixtures/${fixtureId}/result`;
  return action === "clear" ? `${base}?reports=1` : base;
}
