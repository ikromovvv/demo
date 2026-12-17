import type { CompareDays, CompareQuery, TeamAnalytics, TeamComparisonResult, TeamRow } from "./api";

export const COMPARISON_DAYS: readonly CompareDays[] = [7, 30, 90];

export function comparisonPlayers(analytics: TeamAnalytics | null) {
  return (analytics?.members ?? []).filter((player) => player.role !== "coach" && player.shared);
}

export function comparisonTeams(teams: TeamRow[], currentId: number) {
  return teams.filter((team) => team.id !== currentId && (team.role === "owner" || team.role === "coach"));
}

export function comparisonSelection(
  kind: CompareQuery["kind"], left: number, right: number, days: CompareDays, eligible: number[],
): CompareQuery | null {
  if (!COMPARISON_DAYS.includes(days) || !eligible.includes(right)) return null;
  if (kind === "teams") return { kind, right, days };
  if (left === right || !eligible.includes(left)) return null;
  return { kind, left, right, days };
}

export function comparisonValue(value: number | null, locale: string, decimals: number, percent = false) {
  if (value === null || !Number.isFinite(value)) return null;
  return new Intl.NumberFormat(locale, {
    maximumFractionDigits: decimals, minimumFractionDigits: decimals, style: percent ? "percent" : "decimal",
  }).format(percent ? value / 100 : value);
}

export function comparisonAccessDenied(error: unknown): boolean {
  if (!error || typeof error !== "object" || !("status" in error)) return false;
  return error.status === 401 || error.status === 403 || error.status === 404;
}

export function withDistinctLabels<T>(rows: T[], id: (row: T) => number, label: (row: T) => string) {
  return rows.map((row) => {
    const text = label(row);
    const duplicated = rows.some((other) => id(other) !== id(row) && label(other) === text);
    return { row, label: duplicated ? `${text} · #${id(row)}` : text };
  });
}

export function validComparison(data: TeamComparisonResult | null, teamId: number, query: CompareQuery): boolean {
  if (!data || data.kind !== query.kind || data.days !== query.days) return false;
  const left = query.kind === "players" ? query.left : teamId;
  const start = Date.parse(data.start), end = Date.parse(data.end);
  return data.left?.id === left && data.right?.id === query.right
    && Number.isFinite(start) && Number.isFinite(end) && start < end;
}

export function comparisonDate(value: string, locale: string): string | null {
  const instant = new Date(value);
  if (!Number.isFinite(instant.getTime())) return null;
  if (new Intl.Locale(locale).language === "uz") {
    const day = String(instant.getUTCDate()).padStart(2, "0");
    const month = String(instant.getUTCMonth() + 1).padStart(2, "0");
    return `${day}.${month}.${instant.getUTCFullYear()}`;
  }
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(instant);
}
