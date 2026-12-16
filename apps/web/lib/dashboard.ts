import type { MatchListDto, MyStats } from "./api";
import type { MatchView, PlayerStat } from "./types";

export type DashboardData =
  | { status: "loading" }
  | { status: "empty" }
  | { status: "signedOut" }
  | { status: "error" }
  | { status: "ready"; match: MatchView; stats: MyStats | null };

interface DashboardApi {
  getToken(): string | null;
  listMatches(): Promise<{ results: MatchListDto[] }>;
  getMatch(id: string): Promise<MatchView>;
  getMyStats(): Promise<MyStats>;
}

export async function loadDashboard({ getToken, listMatches, getMatch, getMyStats }: DashboardApi): Promise<DashboardData> {
  try {
    if (!getToken()) return { status: "signedOut" };
    const { results } = await listMatches();
    if (!results.length) return { status: "empty" };

    const [newest] = [...results].sort((a, b) => Date.parse(b.played_at ?? b.created_at) - Date.parse(a.played_at ?? a.created_at));
    const [match, stats] = await Promise.all([getMatch(String(newest.id)), getMyStats()]);
    return { status: "ready", match, stats: stats.available ? stats : null };
  } catch {
    return { status: "error" };
  }
}

/** Personal panels require an unambiguous identity from the API. */
export function dashboardPlayer(m: MatchView): PlayerStat | undefined {
  const players = m.players.filter((player) => player.is_me === true);
  return players.length === 1 ? players[0] : undefined;
}
