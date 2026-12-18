import { ApiError, type Api } from "./api.ts";
import { createLiveRefresh } from "./liveRefresh.ts";

export type Telegram = { enabled: boolean; linked: boolean; bot: string };
type Match = { faceit_match_id: string; match_id: number | null; map: string; finished_at: number | null;
  import_state: "importing" | "failed" | null; score: [number, number] | null };
export type History = { linked: boolean; results: Match[]; error?: string };

export function faceitMatchDetails({ map, score, finished_at }: Match) {
  const title = [map, score?.join(" – ")].filter(Boolean).join(" · ") || "FACEIT";
  const date = finished_at && finished_at > 0 ? new Date(finished_at * 1000) : null;
  return { title, date: date && Number.isFinite(date.getTime()) ? date : null };
}

export const telegramStatus = (api: Api) => api.call<Telegram>("/auth/telegram/status");
export const telegramUnlink = (api: Api) => api.call("/auth/telegram/unlink", {});
export async function telegramURL(api: Api, bot: string) {
  const { url } = await api.call<{ url: string }>("/auth/telegram/link", {});
  if (!/^[a-zA-Z0-9_]+$/.test(bot) || !/^https:\/\/t\.me\/[a-zA-Z0-9_]+\?start=[a-zA-Z0-9_-]+$/.test(url)
      || !url.startsWith(`https://t.me/${bot}?start=`)) throw new Error("Unexpected bot address");
  return url;
}
export const history = (api: Api, signal?: AbortSignal) => api.call<History>("/faceit/matches?sparse=1", undefined, "GET", signal);
export async function importMatch(api: Api, id: string, signal?: AbortSignal) {
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(id)) throw new Error("Invalid FACEIT match ID");
  const result = await api.call<{ state?: unknown } | null>(`/faceit/matches/${id}/import`, {}, "POST", signal);
  if (result?.state !== "done" && result?.state !== "importing") throw new Error("Unexpected FACEIT import status");
  return { state: result.state };
}

export type FaceitSnapshot = {
  data: History | null;
  unavailable: boolean;
  busy: boolean;
  notice: "started" | "existing" | "manual" | "failed" | null;
};

const isImporting = (match: Match) => match.match_id === null && match.import_state === "importing";
export const hasPendingImports = (data: History | null | undefined) => data?.results.some(isImporting) ?? false;

export function createFaceitImports(
  api: Api,
  onChange: (snapshot: FaceitSnapshot) => void,
  onTerminal: () => void,
  timeoutMs = 15_000,
) {
  const token = api.token;
  let closed = false;
  let revision = 0;
  let cancelSubmission: (() => void) | undefined;
  let needsRefresh = true;
  let notifyOnResume = false;
  let noticeMatch: string | null = null;
  let reconcileMatch: string | null = null;
  let snapshot: FaceitSnapshot = { data: null, unavailable: false, busy: false, notice: null };
  const current = () => !closed && api.isCurrentToken(token);
  const update = (patch: Partial<FaceitSnapshot>) => {
    snapshot = { ...snapshot, ...patch };
    onChange(snapshot);
  };

  function makeLoader() {
    let reading = false;
    const reads = createLiveRefresh(async (signal) => {
      reading = true;
      const version = revision;
      return { version, data: await history(api, signal) };
    }, current, {
      timeoutMs,
      accept: ({ version, data }) => {
        reading = false;
        // A response that started before a successful POST may still show the old status.
        if (version !== revision) return;
        if (data.error) {
          update({ unavailable: true });
          return;
        }
        needsRefresh = false;
        const previouslyPending = new Set(snapshot.data?.results.filter(isImporting).map(m => m.faceit_match_id));
        const terminal = data.results.some(m => previouslyPending.has(m.faceit_match_id) && !isImporting(m));
        let notice = snapshot.notice === "started" &&
          !data.results.some(m => m.faceit_match_id === noticeMatch && isImporting(m))
          ? null : snapshot.notice;
        const reconciled = data.results.find(m => m.faceit_match_id === reconcileMatch);
        if (reconcileMatch !== null) {
          if (reconciled && isImporting(reconciled)) {
            noticeMatch = reconcileMatch;
            notice = "started";
          } else if (reconciled?.match_id != null) {
            notice = "existing";
          } else {
            notice = "failed";
          }
          reconcileMatch = null;
        }
        update({ data, unavailable: false, notice });
        if (terminal || reconciled?.match_id != null) onTerminal();
      },
      reject: () => {
        reading = false;
        update({ unavailable: true });
      },
    });
    return { ...reads, isReading: () => reading };
  }
  let loader: ReturnType<typeof makeLoader> | null = null;
  const refresh = () => {
    needsRefresh = true;
    loader?.refresh(true);
  };
  const pause = () => {
    loader?.close();
    loader = null;
  };

  return {
    refresh,
    poll() {
      if (loader && !loader.isReading() && hasPendingImports(snapshot.data)) refresh();
    },
    resume() {
      if (!current() || loader) return;
      loader = makeLoader();
      if (notifyOnResume) {
        notifyOnResume = false;
        onTerminal();
      }
      if (needsRefresh || hasPendingImports(snapshot.data)) refresh();
    },
    pause,
    async start(id: string) {
      const data = snapshot.data;
      const row = data?.results.find(m => m.faceit_match_id === id);
      if (!current() || !loader || cancelSubmission || !data?.linked || snapshot.unavailable ||
          !row || row.match_id !== null || isImporting(row)) return;

      const controller = new AbortController();
      let timer: ReturnType<typeof setTimeout> | undefined;
      const deadline = new Promise<never>((_, reject) => {
        cancelSubmission = () => {
          reject(new Error("FACEIT import request interrupted"));
          controller.abort();
        };
        timer = setTimeout(cancelSubmission, timeoutMs);
      });
      update({ busy: true, notice: null });
      try {
        const result = await Promise.race([importMatch(api, id, controller.signal), deadline]);
        if (!current()) return;
        revision++;
        if (result.state === "importing") {
          noticeMatch = id;
          const latest = snapshot.data ?? data;
          const latestRow = latest.results.find(m => m.faceit_match_id === id);
          if (latest.linked && latestRow?.match_id == null) {
            const pending = { ...latestRow ?? row, import_state: "importing" as const };
            const rows = latestRow ? latest.results.map(m => m === latestRow ? pending : m) : [...latest.results, pending];
            update({ data: { ...latest, results: rows }, notice: "started" });
          }
        } else {
          update({ notice: "existing" });
          if (loader) onTerminal();
          else notifyOnResume = true;
        }
        refresh();
      } catch (error) {
        if (!current()) return;
        if (error instanceof ApiError && error.code === "downloads_scope") {
          update({ notice: "manual" });
        } else {
          const ambiguous = !(error instanceof ApiError) || error.status >= 500;
          if (ambiguous) {
            revision++;
            reconcileMatch = id;
          }
          update({ notice: ambiguous ? null : "failed", unavailable: ambiguous || snapshot.unavailable });
          if (ambiguous) refresh();
        }
      } finally {
        clearTimeout(timer);
        cancelSubmission = undefined;
        if (current()) update({ busy: false });
      }
    },
    close() {
      closed = true;
      pause();
      cancelSubmission?.();
    },
  };
}
