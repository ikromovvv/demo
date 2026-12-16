import type { Api, Leaderboard } from "./api.ts";

export const LEADERBOARD_PAGE_SIZE = 25;

export function leaderboardPath(offset: number) {
  return `/leaderboard?limit=${LEADERBOARD_PAGE_SIZE}&offset=${offset}`;
}

export type LeaderboardPayload = Omit<Leaderboard, "total" | "me"> & {
  total?: number;
  me: (Omit<NonNullable<Leaderboard["me"]>, "rank"> & { rank?: number | null }) | null;
};

export function paginatedLeaderboard(payload: LeaderboardPayload, offset: number): Leaderboard {
  if (!payload || !Array.isArray(payload.results)) throw new Error("Invalid leaderboard rows");
  if (payload.total === undefined) {
    // Legacy servers ignored pagination and sent the full ranking. Derive rank before slicing.
    const rank = payload.results.find((row) => row.me)?.rank ?? null;
    return {
      ...payload,
      total: payload.results.length,
      results: payload.results.slice(offset, offset + LEADERBOARD_PAGE_SIZE),
      me: payload.me ? { ...payload.me, rank } : null,
    };
  }
  if (!Number.isSafeInteger(payload.total) || payload.total < 0
    || payload.results.length > Math.min(LEADERBOARD_PAGE_SIZE, Math.max(0, payload.total - offset))) {
    throw new Error("Invalid leaderboard page");
  }
  return { ...payload, total: payload.total, me: payload.me ? { ...payload.me, rank: payload.me.rank ?? null } : null };
}

export function offsetForRank(rank: number | null | undefined) {
  return rank != null && Number.isSafeInteger(rank) && rank > 0
    ? Math.floor((rank - 1) / LEADERBOARD_PAGE_SIZE) * LEADERBOARD_PAGE_SIZE
    : null;
}

export function leaderboardPage(offset: number, total: number, count: number) {
  return {
    first: count ? offset + 1 : 0,
    last: count ? offset + count : 0,
    previous: offset > 0 ? Math.max(0, offset - LEADERBOARD_PAGE_SIZE) : null,
    next: offset + LEADERBOARD_PAGE_SIZE < total ? offset + LEADERBOARD_PAGE_SIZE : null,
  };
}

export class LeaderboardReader {
  private pending?: AbortController;

  invalidate() {
    this.pending?.abort();
    this.pending = undefined;
  }

  async read(api: Pick<Api, "leaderboard">, offset: number, onData: (data: Leaderboard, offset: number) => void, onError: () => void) {
    this.invalidate();
    const request = new AbortController();
    this.pending = request;
    try {
      let page = await api.leaderboard(offset, request.signal);
      if (request.signal.aborted) return;
      function validateTotal(total: number) {
        if (!Number.isSafeInteger(total) || total < 0) throw new Error("Invalid leaderboard count");
      }
      validateTotal(page.total);
      const lastPage = offsetForRank(page.total) ?? 0;
      if (offset > lastPage) {
        // A visibility change can remove the current page. Return to the first page when that happens.
        offset = 0;
        page = await api.leaderboard(offset, request.signal);
        if (request.signal.aborted) return;
        validateTotal(page.total);
      }
      onData(page, offset);
    } catch {
      if (!request.signal.aborted) onError();
    } finally {
      if (this.pending === request) this.pending = undefined;
    }
  }
}
