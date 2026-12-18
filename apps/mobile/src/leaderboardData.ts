import type { Api, Leaderboard } from "./api.ts";

export const LEADERBOARD_PAGE_SIZE = 25;

export function leaderboardPath(offset: number) {
  return `/leaderboard?limit=${LEADERBOARD_PAGE_SIZE}&offset=${offset}`;
}

export type LeaderboardPayload = Omit<Leaderboard, "total" | "me"> & {
  total?: number;
  me: (Omit<NonNullable<Leaderboard["me"]>, "rank"> & { rank?: number | null }) | null;
};

function isCount(value: unknown): value is number {
  return typeof value === "number" && Number.isSafeInteger(value) && value >= 0;
}

function isRank(value: unknown): value is number {
  return isCount(value) && value > 0;
}

function hasValidStats(row: unknown): row is Omit<Leaderboard["results"][number], "rank"> {
  if (!row || typeof row !== "object") return false;
  const fields = row as Record<string, unknown>;
  return typeof fields.user === "string" && typeof fields.me === "boolean" && isCount(fields.matches)
    && [fields.kd, fields.adr, fields.rating].every((metric) => metric === null || Number.isFinite(metric));
}

export function leaderboardExclusions(mine: Leaderboard["me"]) {
  const counts = mine?.excluded;
  if (!counts || typeof counts !== "object") return null;
  const { unverified, risk, flagged } = counts;
  if (![unverified, risk, flagged].every(isCount)) return null;
  const total = unverified + risk + flagged;
  return isCount(total) ? { total, unverified, risk, flagged } : null;
}

export function paginatedLeaderboard(payload: LeaderboardPayload, offset: number): Leaderboard {
  if (!payload || !Array.isArray(payload.results) || !isRank(payload.min_matches)) {
    throw new Error("Invalid leaderboard rows");
  }
  if (payload.total !== undefined && (!isCount(payload.total)
    || payload.results.length > Math.min(LEADERBOARD_PAGE_SIZE, Math.max(0, payload.total - offset)))) {
    throw new Error("Invalid leaderboard page");
  }
  const first = payload.total === undefined ? 1 : offset + 1;
  if (!payload.results.every((row, index) => hasValidStats(row) && row.rank === first + index)) {
    throw new Error("Invalid leaderboard rows");
  }
  const mine = payload.me;
  if (mine !== null && (!hasValidStats(mine) || mine.me !== true || !isCount(mine.needs)
    || (mine.rank != null && (!isRank(mine.rank) || (payload.total !== undefined && mine.rank > payload.total)))
    || (mine.public !== undefined && typeof mine.public !== "boolean")
    || (mine.excluded !== undefined && !leaderboardExclusions({ ...mine, rank: mine.rank ?? null })))) {
    throw new Error("Invalid personal leaderboard data");
  }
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

  private readonly timeoutMs: number;

  constructor(timeoutMs = 15_000) {
    this.timeoutMs = timeoutMs;
  }

  invalidate() {
    const request = this.pending;
    this.pending = undefined;
    request?.abort();
  }

  async read(
    api: Pick<Api, "leaderboard" | "token" | "isCurrentToken">,
    offset: number,
    onData: (data: Leaderboard, offset: number) => void,
    onError: () => void,
  ) {
    this.invalidate();
    const token = api.token;
    if (!api.isCurrentToken(token)) return;
    const request = new AbortController();
    this.pending = request;
    const current = () => this.pending === request && api.isCurrentToken(token);
    let rejectAbort!: () => void;
    const cancelled = new Promise<never>((_, reject) => {
      rejectAbort = () => reject(new Error("Leaderboard request cancelled"));
      request.signal.addEventListener("abort", rejectAbort, { once: true });
    });
    const timer = setTimeout(() => request.abort(), this.timeoutMs);
    const readPage = (next: number) => Promise.race([api.leaderboard(next, request.signal), cancelled]);
    try {
      let page = await readPage(offset);
      if (!current() || request.signal.aborted) return;
      // A visibility change can remove the current page.
      if (offset > (offsetForRank(page.total) ?? 0)) {
        offset = 0;
        page = await readPage(offset);
        if (!current() || request.signal.aborted) return;
      }
      onData(page, offset);
    } catch {
      if (current()) onError();
    } finally {
      clearTimeout(timer);
      request.signal.removeEventListener("abort", rejectAbort);
      if (this.pending === request) this.pending = undefined;
    }
  }
}
