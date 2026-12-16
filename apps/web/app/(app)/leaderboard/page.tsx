"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, LocateFixed, Trophy } from "lucide-react";
import { getLeaderboard, getToken, SESSION_CHANGED, TOKEN_KEY, type Leaderboard } from "@/lib/api";
import { watchFriendSession, type FriendSession } from "@/lib/friend-session";
import { useI18n } from "@/lib/i18n";
import { coalesceLeaderboardRefresh, lastLeaderboardOffset, leaderboardUnauthorized, leaderboardValue, LEADERBOARD_LIMIT, positionOffset } from "@/lib/leaderboard";

const button = "inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-line px-3 py-2 text-sm font-semibold hover:border-primary focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50";

type PageResponse =
  | { request: number; status: "ready"; page: Leaderboard }
  | { request: number; status: "failed" | "unauthorized" };
type PageSelection = { offset: number; request: number };

export default function LeaderboardPage() {
  const { t } = useI18n();
  const [session, setSession] = useState<FriendSession>();
  const [foregroundRevision, setForegroundRevision] = useState(0);
  useEffect(() => {
    const watcher = watchFriendSession(getToken, setSession);
    const changed = () => watcher.sync(true);
    const refresh = coalesceLeaderboardRefresh(() => {
      if (document.visibilityState !== "visible") return;
      watcher.sync();
      setForegroundRevision((n) => n + 1);
    }, (run) => window.requestAnimationFrame(run), (id) => window.cancelAnimationFrame(id));
    const foreground = () => {
      if (document.visibilityState === "visible") refresh.request();
    };
    const storage = (event: StorageEvent) => {
      if (event.key === TOKEN_KEY || event.key === null) changed();
    };
    window.addEventListener("storage", storage);
    window.addEventListener(SESSION_CHANGED, changed);
    window.addEventListener("focus", foreground);
    document.addEventListener("visibilitychange", foreground);
    watcher.sync();
    return () => {
      refresh.dispose();
      watcher.dispose();
      window.removeEventListener("storage", storage);
      window.removeEventListener(SESSION_CHANGED, changed);
      window.removeEventListener("focus", foreground);
      document.removeEventListener("visibilitychange", foreground);
    };
  }, []);

  if (!session) return <p className="card p-6 text-muted" role="status">{t("lb.loading")}</p>;
  if (!session.signedIn || !session.isCurrent()) return <SignInNotice />;

  return <LeaderboardSession key={session.revision} isCurrent={session.isCurrent} foregroundRevision={foregroundRevision} />;
}

function SignInNotice() {
  const { t } = useI18n();
  return <div className="card space-y-3 p-6">
    <p className="text-muted">{t("an.signin")}</p>
    <Link href="/login" className={button}>{t("login.title")}</Link>
  </div>;
}

function LeaderboardSession({ isCurrent, foregroundRevision }: { isCurrent: () => boolean; foregroundRevision: number }) {
  const { t, lang } = useI18n();
  const [selection, setSelection] = useState<PageSelection>({ offset: 0, request: 0 });
  const [response, setResponse] = useState<{ foregroundRevision: number; value: PageResponse }>();
  const requestRef = useRef<AbortController | null>(null);
  const myRow = useRef<HTMLTableRowElement | null>(null);
  const jumpPending = useRef(false);
  const fresh = response?.foregroundRevision === foregroundRevision ? response.value : undefined;
  const current = fresh?.request === selection.request ? fresh : undefined;
  const data = current?.status === "ready" ? current.page : undefined;
  // Keep page controls available during a page transition. Standing and rows come only from the selected response.
  const availableTotal = fresh?.status === "ready" ? fresh.page.total : undefined;

  function select(offset: number, jump = false) {
    if (!isCurrent()) return;
    jumpPending.current = jump;
    requestRef.current?.abort();
    setSelection((previous) => ({ offset, request: previous.request + 1 }));
  }

  useEffect(() => {
    if (!isCurrent()) return;
    const controller = new AbortController();
    requestRef.current = controller;
    const active = () => requestRef.current === controller && !controller.signal.aborted && isCurrent();
    getLeaderboard(LEADERBOARD_LIMIT, selection.offset, controller.signal).then((page) => {
      if (!active()) return;
      const last = lastLeaderboardOffset(page.total);
      if (selection.offset > last) {
        setSelection((previous) => ({ offset: last, request: previous.request + 1 }));
      } else {
        setResponse({ foregroundRevision, value: { request: selection.request, status: "ready", page } });
      }
    }).catch((error) => {
      if (active()) setResponse({ foregroundRevision, value: { request: selection.request, status: leaderboardUnauthorized(error) ? "unauthorized" : "failed" } });
    });
    return () => controller.abort();
  }, [selection, foregroundRevision, isCurrent]);

  useEffect(() => {
    if (!data || !jumpPending.current || !isCurrent()) return;
    jumpPending.current = false;
    myRow.current?.focus();
  }, [data, isCurrent]);

  if (!isCurrent() || current?.status === "unauthorized") return <SignInNotice />;
  const formatter = new Intl.NumberFormat(lang);
  const me = data?.me;
  const mineOffset = positionOffset(me?.rank ?? null);
  const excluded = me ? me.excluded.unverified + me.excluded.risk + me.excluded.flagged : 0;
  const offset = selection.offset;
  const value = (entry: number | null, digits?: number, percent?: boolean) => leaderboardValue(entry, lang, digits, percent)
    ?? <span title={t("lb.unavailable")} aria-label={t("lb.unavailable")} className="text-muted">—</span>;

  return (
    <div className="w-full min-w-0 max-w-full space-y-5">
      <header>
        <h1 className="flex items-center gap-2 text-2xl font-bold"><Trophy className="shrink-0 text-warning" size={22} aria-hidden="true" />{t("plan.leaderboard.t")}</h1>
        {data && <p className="mt-1 text-sm text-muted">{t("lb.rule", { n: data.min_matches })}</p>}
      </header>

      {me && (
        <section aria-labelledby="mine" className="card-glow p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="mine" className="text-sm font-semibold text-muted">{t("lb.you")}</h2>
              <p className="mt-1 text-xl font-bold">{me.rank === null ? t("lb.unranked") : t("lb.myRank", { n: formatter.format(me.rank) })}</p>
            </div>
            {mineOffset !== null && <button type="button" onClick={() => {
              if (mineOffset === offset) myRow.current?.focus();
              else select(mineOffset, true);
            }} className={button}>
              <LocateFixed size={16} aria-hidden="true" /> {t("lb.jump")}
            </button>}
          </div>
          <p className="mt-2 text-sm text-muted">{t("lb.counted", { n: me.matches })}</p>
          {me.needs > 0 && <p className="mt-1 text-sm text-warning">{t("lb.needs", { n: me.needs })}</p>}
          {excluded > 0 && (
            <p className="mt-1 text-sm text-muted">
              {t("lb.left", { n: excluded })}
              {me.excluded.unverified > 0 && ` · ${t("lb.unverified", { n: me.excluded.unverified })}`}
              {me.excluded.risk > 0 && ` · ${t("lb.risk", { n: me.excluded.risk })}`}
              {me.excluded.flagged > 0 && ` · ${t("lb.flagged", { n: me.excluded.flagged })}`}
            </p>
          )}
          {!me.public && <p className="mt-1 text-sm text-muted">{t("lb.private")}</p>}
        </section>
      )}

      <section aria-label={t("plan.leaderboard.t")} className="card min-w-0 max-w-full" aria-busy={!current}>
        {availableTotal !== undefined && availableTotal > 0 && (
          <nav aria-label={t("lb.pagination")} className="flex flex-wrap items-center justify-between gap-2 border-b border-line p-3 sm:px-4">
            <p className="text-sm text-muted" aria-live="polite">
              {data && t("lb.range", { from: formatter.format(offset + 1), to: formatter.format(offset + data.results.length), total: formatter.format(data.total) })}
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={offset === 0} onClick={() => select(Math.max(0, offset - LEADERBOARD_LIMIT))} className={button}>
                <ChevronLeft size={16} aria-hidden="true" /> {t("lb.prev")}
              </button>
              <button type="button" disabled={offset >= lastLeaderboardOffset(availableTotal)} onClick={() => select(offset + LEADERBOARD_LIMIT)} className={button}>
                {t("lb.next")} <ChevronRight size={16} aria-hidden="true" />
              </button>
            </div>
          </nav>
        )}
        {!current && <p className="p-5 text-sm text-muted" role="status">{t("lb.loading")}</p>}
        {current?.status === "failed" && <div className="space-y-3 p-5">
          <p role="alert" className="text-sm text-error">{t("lb.failed")}</p>
          <button type="button" onClick={() => select(offset)} className={button}>{t("lb.retry")}</button>
        </div>}
        {data && !data.results.length && <p className="p-5 text-sm text-muted">{t("lb.empty")}</p>}
        {!!data?.results.length && <>
          <p className="px-3 py-2 text-xs text-muted sm:hidden">{t("lb.scroll")}</p>
          <div role="region" aria-label={t("plan.leaderboard.t")} tabIndex={0} className="max-w-full overflow-x-auto rounded-lg focus-visible:outline-2 focus-visible:outline-primary">
            <table className="w-full min-w-[34rem] text-sm">
              <thead className="bg-elevated/40 text-left text-xs uppercase text-muted">
                <tr>{[t("lb.rank"), t("lb.player"), t("an.matches"), t("an.rating"), "K/D", "ADR", "KAST"].map((h) => <th key={h} scope="col" className="px-3 py-2.5 font-semibold">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line font-mono">
                {data.results.map((row) => (
                  <tr key={row.rank} ref={row.me ? myRow : undefined} tabIndex={row.me ? -1 : undefined}
                    className={row.me ? "bg-primary/10 focus-visible:outline-2 focus-visible:outline-primary" : ""}>
                    <td className="px-3 py-2.5">{formatter.format(row.rank)}</td>
                    <th scope="row" className="max-w-48 break-words px-3 py-2.5 text-left font-sans font-semibold">
                      {row.user}{row.me && <span className="ml-2 rounded bg-cyan/20 px-1.5 py-0.5 text-[10px] font-bold text-cyan">{t("common.you")}</span>}
                    </th>
                    <td className="px-3 py-2.5">{formatter.format(row.matches)}</td>
                    <td className="px-3 py-2.5">{value(row.rating)}</td>
                    <td className="px-3 py-2.5">{value(row.kd)}</td>
                    <td className="px-3 py-2.5">{value(row.adr, 1)}</td>
                    <td className="px-3 py-2.5">{value(row.kast_pct, 1, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>}
      </section>
    </div>
  );
}
