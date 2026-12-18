import type { DemoDto, FaceitMatchDto } from "./api";

export const DONE = new Set(["analyzed", "ready", "failed", "unavailable", "needs_attention"]);

// A fresh first page may omit a demo still being tracked.
export function mergeDemos(previous: DemoDto[], page: DemoDto[]) {
  const listed = new Set(page.map((d) => d.id));
  return [...previous.filter((d) => !listed.has(d.id) && !DONE.has(d.status)), ...page];
}

export function mergeHistory(previous: FaceitMatchDto[], page: {results: FaceitMatchDto[]; error?: string}) {
  if (page.error) return previous;
  const tracked = new Map(previous.filter((m) => m.import_state === "importing").map((m) => [m.faceit_match_id, m]));
  const rows = page.results.map((m) => {
    const pending = tracked.get(m.faceit_match_id);
    tracked.delete(m.faceit_match_id);
    return pending && !m.match_id && !m.import_state ? pending : m;
  });
  return [...tracked.values(), ...rows];
}

export function faceitCardStats(match: FaceitMatchDto) {
  const seconds = match.finished_at;
  const finished = typeof seconds === "number" && seconds > 0 ? new Date(seconds * 1000) : null;
  const { kills, deaths, assists } = match;
  return {
    date: finished && Number.isFinite(finished.getTime()) ? finished.toISOString() : null,
    mine: kills == null && deaths == null && assists == null ? null : { kills, deaths, assists, rating: null },
  };
}

export function refreshOnFocus(target: Window, refresh: () => void) {
  target.addEventListener("focus", refresh);
  return () => target.removeEventListener("focus", refresh);
}

export function nextPollDelay(previous: number, changed: boolean, failure?: {status?: number; retryAfter?: number}) {
  if (failure?.status === 429) return Math.min(3_600_000, Math.max(60_000, (failure.retryAfter || 0) * 1000));
  if (changed) return 2000;
  return Math.min(failure ? 60_000 : 30_000, previous * 2);
}
