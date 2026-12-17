import type { Lang } from "./i18n.ts";
import { ApiError, type Api, type TeamAnalytics, type TeamDetail, type TeamRole, type TeamRow } from "./api.ts";

export const comparisonDays = [7, 30, 90] as const;
export type ComparisonDays = typeof comparisonDays[number];
export type ComparisonKind = "players" | "teams";
export type ComparisonSide = {
  id: number; name: string; matches: number; players: number;
  kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null;
};
export type TeamComparisonResult = {
  kind: ComparisonKind; days: ComparisonDays; start: string; end: string; formula: string;
  left: ComparisonSide; right: ComparisonSide;
};

export type TeamSnapshot = { team: TeamDetail; stats: TeamAnalytics | null };
export type TeamLoadProblem = "permission" | "offline";
export const teamPermissionDenied = (error: unknown) => error instanceof ApiError && [401, 403, 404].includes(error.status);

export class TeamReader {
  private pending?: AbortController;

  invalidate() {
    this.pending?.abort();
    this.pending = undefined;
  }

  async read(api: Pick<Api, "call">, teamId: number, onData: (data: TeamSnapshot) => void, onError: (problem: TeamLoadProblem) => void) {
    this.invalidate();
    const request = new AbortController();
    this.pending = request;
    const path = `/auth/teams/${teamId}`;
    try {
      const team = await api.call<TeamDetail>(path, undefined, "GET", request.signal);
      if (request.signal.aborted) return;
      const stats = await api.call<TeamAnalytics>(path + "/analytics", undefined, "GET", request.signal).catch(() => null);
      if (!request.signal.aborted) onData({ team, stats });
    } catch (error) {
      if (!request.signal.aborted) onError(teamPermissionDenied(error) ? "permission" : "offline");
    } finally {
      if (this.pending === request) this.pending = undefined;
    }
  }
}

export function comparisonLabels(sides: { id: number; name: string }[]) {
  const counts = new Map<string, number>();
  const nameKey = (name: string) => name.trim().toLowerCase();
  for (const { name } of sides) {
    const key = nameKey(name);
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return sides.map(({ id, name }) => ({
    id: String(id),
    label: (counts.get(nameKey(name)) ?? 0) > 1 ? `${name} (#${id})` : name,
  }));
}

export function comparisonDate(date: string, lang: Lang) {
  return new Date(date).toLocaleDateString(lang, {
    timeZone: "UTC", year: "numeric", month: "numeric", day: "numeric",
  });
}

export function validComparison(data: TeamComparisonResult | null, kind: ComparisonKind, days: ComparisonDays, left: number, right: number) {
  return data?.kind === kind && data.days === days && data.left?.id === left && data.right?.id === right
    && Number.isFinite(Date.parse(data.start)) && Number.isFinite(Date.parse(data.end));
}

export const canCompareTeams = (role: TeamRole) => role === "owner" || role === "coach";

export function playerComparisonOptions(team: TeamDetail, stats: TeamAnalytics | null) {
  if (!canCompareTeams(team.my_role) || !stats) return [];
  const shared = new Set(stats.members.filter((member) => member.shared).map((member) => member.user_id));
  return team.roster.filter((member) => member.role !== "coach" && member.share_stats && shared.has(member.user_id));
}

export const otherComparisonTeams = (teams: TeamRow[], currentId: number) =>
  teams.filter(({ id, role }) => id !== currentId && canCompareTeams(role));

export function comparisonPath(teamId: number, kind: ComparisonKind, left: number | null, right: number | null, days: ComparisonDays) {
  const validId = (id: number | null): id is number => id !== null && Number.isSafeInteger(id) && id > 0;
  if (!validId(teamId) || !validId(right) || !comparisonDays.includes(days)) return null;
  if (kind === "players" && (!validId(left) || right === left)) return null;
  if (kind === "teams" && right === teamId) return null;
  const leftParam = kind === "players" ? `&left=${left}` : "";
  return `/auth/teams/${teamId}/compare?kind=${kind}${leftParam}&right=${right}&days=${days}`;
}
