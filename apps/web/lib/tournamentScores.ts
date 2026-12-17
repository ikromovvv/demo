import type { FixtureScore, TFixture, TournamentBrief, TournamentMode } from "./api";

export function parseFixtureScore(a: string, b: string): FixtureScore | null {
  if (!/^\d{1,2}$/.test(a) || !/^\d{1,2}$/.test(b) || Number(a) === Number(b)) return null;
  return { score_a: Number(a), score_b: Number(b) };
}

export function canReportScore(fixture: TFixture): boolean {
  if (!fixture.my_side) return false;
  if (fixture.score_status === "none") return true;
  return fixture.score_status === "pending" && !!fixture.reported_by && fixture.my_side !== fixture.reported_by;
}


export function tournamentList(data: TournamentBrief[] | { results: TournamentBrief[]; modes: TournamentMode[] }) {
  if (Array.isArray(data)) return { rows: data, supportsTeams: false };
  return { rows: data.results, supportsTeams: data.modes.includes("team") };
}
