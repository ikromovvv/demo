import { ApiError, type Api, type MatchListItem } from "./api.ts";

export type MatchSource = "all" | "faceit" | "other";

export function filterMatchHistory(rows: MatchListItem[], source: MatchSource) {
  if (source === "all") return rows;
  return rows.filter((row) => (row.demo?.source === "faceit") === (source === "faceit"));
}

export type MatchHistory = {
  rows: MatchListItem[] | null;
  hasMore: boolean;
  loadingMore: boolean;
  loadingHead: boolean;
  refreshing: boolean;
  loadFailed: boolean;
  moreFailed: boolean;
};

export function createMatchHistory(
  api: Pick<Api, "token" | "isCurrentToken" | "matchesPage">,
  update: (history: MatchHistory) => void,
  timeoutMs = 15_000,
) {
  const token = api.token;
  let history: MatchHistory = {
    rows: null, hasMore: false, loadingMore: false, loadingHead: false, refreshing: false, loadFailed: false, moreFailed: false,
  };
  let nextPage = 2;
  let latestHead: MatchListItem[] = [];
  let headCount: number | undefined;
  let resetOffset = false;
  let closed = false;
  let active: AbortController | undefined;
  let interrupt: (() => void) | undefined;
  let pendingRefresh: boolean | undefined;
  const current = () => !closed && api.isCurrentToken(token);
  const publish = (patch: Partial<MatchHistory>) => {
    history = { ...history, ...patch };
    update(history);
  };

  async function read(page: number, manual: boolean) {
    const controller = new AbortController();
    active = controller;
    const first = page === 1;
    if (first) publish({ loadingHead: true, refreshing: manual, loadFailed: false });
    else publish({ loadingMore: true, moreFailed: false });
    let timer: ReturnType<typeof setTimeout> | undefined;
    const deadline = new Promise<never>((_, reject) => {
      interrupt = () => {
        reject(new Error("Match history request interrupted"));
        controller.abort();
      };
      timer = setTimeout(interrupt, timeoutMs);
    });
    try {
      const data = await Promise.race([api.matchesPage(page, controller.signal), deadline]);
      if (!current() || controller.signal.aborted) return;
      if (!Array.isArray(data?.results)) throw new Error("Missing match history");
      const more = typeof data.next === "string" && data.next.length > 0;
      const count = typeof data.count === "number" && Number.isSafeInteger(data.count) && data.count >= 0 ? data.count : undefined;
      // If page one contains the full history it is authoritative. Otherwise keep
      // loaded rows, including those pushed onto page two by newly added matches.
      const retain = !first || more;
      const rows = new Map((retain ? history.rows ?? [] : []).map((row) => [row.id, row]));
      const newIds = new Set(data.results.filter((row) => !rows.has(row.id)).map((row) => row.id));
      for (const row of data.results) rows.set(row.id, row);
      if (first) {
        // A changed head can invalidate the old offset, especially when the pages no
        // longer overlap. Restart the cursor and fill the gap on demand.
        const overlap = data.results.findIndex((row) => row.id === latestHead[0]?.id);
        const prependOnly = overlap >= 0 && data.results.slice(overlap).every((row, i) => row.id === latestHead[i]?.id);
        // Linking an older match can change the total without changing page one.
        // Its insertion can invalidate any offset beyond the head.
        const shiftedTail = count !== undefined && headCount !== undefined && count !== headCount + newIds.size;
        resetOffset ||= !prependOnly || shiftedTail;
        if (!retain || resetOffset) nextPage = 2;
        latestHead = data.results;
        headCount = count;
      } else {
        nextPage = page + 1;
      }
      const hasMore = first && retain && !resetOffset ? history.hasMore : more;
      resetOffset = false;
      publish({
        rows: [...rows.values()],
        hasMore,
        loadFailed: false,
        moreFailed: first && retain ? history.moreFailed : false,
      });
    } catch (error) {
      if (!current()) return;
      if (first) {
        if (manual || history.rows === null) publish({ loadFailed: true });
      } else {
        publish({ moreFailed: true });
        if (error instanceof ApiError && error.status === 404) {
          resetOffset = true;
          nextPage = 2;
          pendingRefresh ??= false;
        }
      }
    } finally {
      clearTimeout(timer);
      interrupt = undefined;
      active = undefined;
      const followUp = pendingRefresh;
      pendingRefresh = undefined;
      if (current()) {
        publish({ loadingMore: false, loadingHead: false, refreshing: false });
        if (followUp !== undefined) void read(1, followUp);
      }
    }
  }

  return {
    refresh(manual = false) {
      if (!current()) return;
      if (active) pendingRefresh = (pendingRefresh ?? false) || manual;
      else void read(1, manual);
    },
    loadMore() {
      if (!current() || active || !history.hasMore) return;
      void read(nextPage, false);
    },
    close() {
      closed = true;
      interrupt?.();
    },
  };
}
