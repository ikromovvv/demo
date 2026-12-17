export const LEADERBOARD_LIMIT = 25;

export function positionOffset(rank: number | null): number | null {
  return rank !== null && Number.isSafeInteger(rank) && rank > 0
    ? Math.floor((rank - 1) / LEADERBOARD_LIMIT) * LEADERBOARD_LIMIT
    : null;
}

export function lastLeaderboardOffset(total: number): number {
  return positionOffset(total) ?? 0;
}

export function leaderboardValue(value: number | null, locale: string, digits = 2, percent = false): string | null {
  if (value === null || !Number.isFinite(value)) return null;
  return new Intl.NumberFormat(locale, {
    style: percent ? "percent" : "decimal", minimumFractionDigits: digits, maximumFractionDigits: digits,
  }).format(percent ? value / 100 : value);
}

export function leaderboardUnauthorized(error: unknown): boolean {
  return typeof error === "object" && error !== null && "status" in error && (error.status === 401 || error.status === 403);
}

export function coalesceLeaderboardRefresh(
  refresh: () => void,
  schedule: (run: () => void) => number,
  cancel: (id: number) => void,
) {
  let pending: number | null = null;
  return {
    request() {
      if (pending !== null) return;
      pending = schedule(() => {
        pending = null;
        refresh();
      });
    },
    dispose() {
      if (pending !== null) cancel(pending);
      pending = null;
    },
  };
}
