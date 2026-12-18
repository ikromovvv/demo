import type { Api, Demo } from "./api.ts";
import { demoState } from "./demoStatus.ts";

const MAX_IDS = 50;
const RECENT_ROWS = 20;
const REQUEST_TIMEOUT_MS = 15_000;
type Progress = Omit<Demo, "original_name">;

export interface DemoImportsSnapshot {
  rows: Progress[] | null;
  busy: "refresh" | "progress" | "retry" | null;
  retryId: number | null;
  loadFailed: boolean;
  retryFailedId: number | null;
}

export function importedMatchId(demo: Progress): number | null {
  const id = demo.match_id;
  return (demo.status === "analyzed" || demo.status === "ready") && id !== null && Number.isSafeInteger(id) && id > 0 ? id : null;
}

function validateStatus(row: Progress): Progress {
  if (!row || !Number.isSafeInteger(row.id) || row.id < 1 ||
      (row.match_id !== null && (!Number.isSafeInteger(row.match_id) || row.match_id < 1))) {
    throw new Error("Invalid demo import response");
  }
  demoState(row);
  return { id: row.id, status: row.status, error: row.error, match_id: row.match_id };
}

export function createDemoImports(
  api: Pick<Api, "token" | "isCurrentToken" | "call">,
  publish: (snapshot: DemoImportsSnapshot) => void,
  matchAvailable: () => void,
  timeoutMs = REQUEST_TIMEOUT_MS,
) {
  const token = api.token;
  let snapshot: DemoImportsSnapshot = { rows: null, busy: null, retryId: null, loadFailed: false, retryFailedId: null };
  let foreground = false;
  let closed = false;
  let refreshQueued = false;
  let request: AbortController | null = null;
  const active = () => !closed && foreground && api.isCurrentToken(token);
  const update = (patch: Partial<DemoImportsSnapshot>) => {
    snapshot = { ...snapshot, ...patch };
    publish(snapshot);
  };

  function replaceRows(rows: Progress[]) {
    const previous = snapshot.rows;
    update({ rows });
    if (previous && rows.some((row) => {
      const matchId = importedMatchId(row);
      return matchId !== null && !previous.some((old) => old.id === row.id && importedMatchId(old) === matchId);
    })) matchAvailable();
  }

  async function run(kind: NonNullable<DemoImportsSnapshot["busy"]>, retryId: number | null,
    load: (signal: AbortSignal) => Promise<Progress[]>) {
    if (!active() || request) return;
    const ownRequest = new AbortController();
    request = ownRequest;
    update({ busy: kind, retryId, ...(kind === "retry" ? { retryFailedId: null } : {}) });
    const current = () => request === ownRequest && active();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let cancelled = () => {};
    const deadline = new Promise<never>((_resolve, reject) => {
      cancelled = () => reject(new Error("Demo import request was cancelled"));
      ownRequest.signal.addEventListener("abort", cancelled, { once: true });
      timer = setTimeout(() => {
        reject(new Error("Demo import request timed out"));
        ownRequest.abort();
      }, timeoutMs);
    });
    try {
      const rows = await Promise.race([load(ownRequest.signal), deadline]);
      if (!current()) return;
      replaceRows(rows);
      update({ loadFailed: false, ...(kind === "refresh" ? { retryFailedId: null } : {}) });
    } catch {
      if (current()) update(kind === "retry" ? { retryFailedId: retryId } : { loadFailed: true });
    } finally {
      clearTimeout(timer);
      ownRequest.signal.removeEventListener("abort", cancelled);
      if (current()) {
        request = null;
        update({ busy: null, retryId: null });
        if (refreshQueued) {
          refreshQueued = false;
          void refresh();
        }
      }
    }
  }

  function refresh() {
    if (!active()) return;
    if (request) {
      refreshQueued = true;
      return;
    }
    return run("refresh", null, async (signal) => {
      const page = await api.call<{ results: Progress[] }>("/demos", undefined, "GET", signal);
      return page.results.slice(0, RECENT_ROWS).map(validateStatus);
    });
  }

  function pause() {
    foreground = false;
    refreshQueued = false;
    const pending = request;
    request = null;
    pending?.abort();
  }

  return {
    resume() {
      if (closed || foreground) return;
      foreground = true;
      return refresh();
    },
    pause,
    close() { closed = true; pause(); },
    refresh,
    poll() {
      if (!active() || request || snapshot.loadFailed) return;
      const rows = snapshot.rows ?? [];
      const ids = [...new Set(rows.filter((row) => !demoState(row).terminal).map((row) => row.id))].slice(0, MAX_IDS);
      if (!ids.length) return;
      return run("progress", null, async (signal) => {
        const page = await api.call<{ results: Progress[] }>(`/demos/progress?ids=${ids.join(",")}`, undefined, "GET", signal);
        const requested = new Set(ids);
        const latest = new Map(page.results.map((row) => {
          const status = validateStatus(row);
          return [status.id, status];
        }));
        return rows.flatMap((row) => {
          if (!requested.has(row.id)) return [row];
          const current = latest.get(row.id);
          // Omitted IDs are no longer visible. Stop showing and polling those rows.
          return current ? [{ ...row, status: current.status, error: current.error, match_id: current.match_id }] : [];
        });
      });
    },
    retry(id: number) {
      const rows = snapshot.rows;
      if (!rows?.some((row) => row.id === id && row.status === "failed")) return;
      return run("retry", id, async (signal) => {
        const result = validateStatus(await api.call<Progress>(`/demos/${id}/reprocess`, {}, "POST", signal));
        if (result.id !== id) throw new Error("Unexpected demo import ID");
        return rows.map((row) => row.id === id ? result : row);
      });
    },
  };
}
