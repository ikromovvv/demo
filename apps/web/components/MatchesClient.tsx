"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Clapperboard, FileUp, Loader2, LogIn, XCircle } from "lucide-react";
import { demoProgress, getToken, importFaceitMatch, listDemos, listFaceitMatches, listMatches, type FaceitMatchDto, uploadDemo, type DemoDto, type MatchListDto } from "@/lib/api";
import { DONE, faceitMatchDate, mergeDemos, mergeHistory, nextPollDelay, refreshOnFocus } from "@/lib/progress";
import { createLiveRefresh, subscribeLive } from "@/lib/live";
import { mapLabel } from "@/lib/data";
import { claimFaceitImport, newestFaceitImport } from "@/lib/faceit-auto";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { matchDateOptions } from "@/lib/regional";
import { useT, type T } from "@/lib/i18n";
import { fmtDuration } from "@/lib/moments";
import type { TeamInfo } from "@/lib/types";
import { useAccount } from "./AppShell";
import { MatchOverview, type MatchFilter } from "./MatchOverview";
const badges: Record<string, [string,string]> = {
  dust2:["D2","#ffc16b"], mirage:["M","#f59077"], ancient:["AC","#64deb1"], anubis:["AN","#65c7ea"],
  inferno:["IN","#ff8276"], nuke:["NU","#83aaff"], overpass:["OP","#e2cc79"], vertigo:["V","#c7abff"], train:["TR","#a6c0ce"]
};
function MapBadge({map}:{map:string}) {
  const key=map.toLowerCase().replace(/^de_/,"").replaceAll(" ","");
  const [label,color]=badges[key] ?? [key.slice(0,2).toUpperCase(),"#baa4ff"];
  return <span aria-hidden className="grid size-11 shrink-0 place-items-center rounded-xl border text-base font-black tracking-tight"
    style={{color,borderColor:color+"55",background:"linear-gradient(135deg,"+color+"38,transparent 70%),repeating-linear-gradient(-45deg,transparent 0 6px,"+color+"11 6px 7px)"}}>{label}</span>;
}

const CS2_MAGIC = "PBDEMS2\0";

const CHIP: Record<string, string> = { ace: "ACE", "4k": "4K", clutch: "Clutch", "3k": "3K" };

function StatusPill({ status }: { status: string }) {
  const t = useT();
  if (status === "failed")
    return <span className="inline-flex items-center gap-1 text-xs text-error"><XCircle size={14} aria-hidden="true" /> {t("ml.failed")}</span>;
  if (DONE.has(status))
    return <span className="inline-flex items-center gap-1 text-xs text-success"><CheckCircle2 size={14} aria-hidden="true" /> {t("ml.analyzed")}</span>;
  return <span className="inline-flex items-center gap-1 text-xs text-cyan"><Loader2 size={14} className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> {status}</span>;
}

interface CardData {
  href: string;
  map: string;
  teams: [TeamInfo, TeamInfo] | null;
  meTeam?: TeamInfo;
  duration: number | null;
  date: string | null;
  moments: Record<string, number>;
  mine?: { kills: number | null; deaths: number | null; assists: number | null; rating: number | null } | null;
  clips: number;
  pending?: Pick<FaceitMatchDto, "score" | "won"> & {
    id: string; state: FaceitMatchDto["import_state"]; error: string;
  }; // FACEIT match without an imported demo
  source?: string;
  sample?: boolean;
}


function Wrap({ c, className, children }: { c: CardData; className: string; children: React.ReactNode }) {
  return c.pending ? <div className={className}>{children}</div> : <Link href={c.href} className={className}>{children}</Link>;
}

function MatchRow({ c, canDownload, onImport, onExisting }: {
  c: CardData;
  canDownload: boolean;
  onImport: (id: string) => void;
  onExisting: () => void;
}) {
  const t = useT();
  const format = useRegionalFormats();
  const [a, b] = c.teams ?? [];
  const left = c.meTeam ?? a;
  const right = c.teams ? (left === a ? b : a) : undefined;
  const won = c.pending ? c.pending.won : c.meTeam && left && right ? (left.score === right.score ? null : left.score > right.score) : null;
  const score = c.pending ? c.pending.score : left && right ? [left.score, right.score] : null;
  const time = c.date ? new Date(c.date) : null;
  const [fetching, setFetching] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "unavailable" | "existing" } | { kind: "error"; message: string } | null>(null);
  const importing = fetching || c.pending?.state === "importing";
  const unavailable = feedback?.kind === "unavailable";
  const existing = feedback?.kind === "existing";
  const download = () => {
    const token = getToken();
    if (!c.pending || !canDownload || !token || importing) return;
    const id = c.pending.id;
    setFeedback(null);
    setFetching(true);
    importFaceitMatch(id)
      .then(({ state }) => {
        if (getToken() !== token) return;
        if (state === "importing") onImport(id);
        else {
          setFeedback({ kind: "existing" });
          onExisting();
        }
      })
      .catch((e: Error & { code?: string }) => {
        if (getToken() !== token) return;
        setFeedback(e.code === "downloads_scope" ? { kind: "unavailable" } : { kind: "error", message: e.message });
      })
      .finally(() => setFetching(false));
  };
  return (
    <Wrap c={c} className={`group relative grid grid-cols-[minmax(0,1.6fr)_130px_110px_110px_90px_150px] items-center gap-3 overflow-hidden border-b border-line px-4 py-3 transition-colors last:border-0 max-md:grid-cols-[minmax(0,1fr)_auto] ${c.pending ? "" : "hover:bg-elevated/60"}`}>
      <span aria-hidden="true" className={`absolute inset-y-0 left-0 w-1 ${won === null ? "bg-line" : won ? "bg-success" : "bg-error"}`} />
      <div className="flex min-w-0 items-center gap-3">
        <MapBadge map={c.map} />
        <div className="min-w-0">
          <p className="flex items-center gap-2 font-semibold">
            <span className="truncate">{mapLabel(c.map) || "–"}</span>
            {score && (
              <span className={`font-mono text-sm ${won === null ? "text-muted" : won ? "text-success" : "text-error"}`}>{score[0]}–{score[1]}</span>
            )}
            {c.sample && <span className="rounded bg-cyan/20 px-1.5 py-0.5 text-[10px] font-bold text-cyan">{t("ml.sample")}</span>}
          </p>
          <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
            {!feedback && c.pending?.state === "failed" && <span className="max-w-[28rem] truncate text-error" title={c.pending.error}>{c.pending.error}</span>}
            {c.pending && canDownload && !existing && <span className="rounded bg-warning/15 px-1.5 py-0.5 text-[10px] font-bold text-warning">{t("ml.noDemo")}</span>}
            {c.source && <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${c.source === "faceit" ? "bg-primary/15 text-primary" : "bg-elevated"}`}>{c.source === "faceit" ? "FACEIT" : t("ml.other")}</span>}
            {time ? format.date(time, matchDateOptions(format.locale, true)) : fmtDuration(c.duration, t)}
          </p>
          {c.mine && <div className="mt-1 font-mono text-xs text-muted md:hidden">{c.mine.kills ?? "–"} / {c.mine.deaths ?? "–"} / {c.mine.assists ?? "–"}</div>}
          {feedback && (
            <p role="status" className={`mt-1 text-xs ${feedback.kind === "error" ? "text-error" : "text-muted"}`}>
              {feedback.kind === "error" ? feedback.message : t(unavailable ? "ml.autoUnavailable" : "ml.alreadyUploaded")}
            </p>
          )}
        </div>
      </div>
      <p className="whitespace-nowrap text-center font-mono text-sm max-md:hidden">
        {c.mine ? <><b>{c.mine.kills ?? "–"}</b> / {c.mine.deaths ?? "–"} / {c.mine.assists ?? "–"}</> : <span className="text-muted">–</span>}
      </p>
      <div className="max-md:hidden">
        {c.mine?.rating != null ? (
          <>
            <p className="text-center font-mono text-sm font-bold">{c.mine.rating.toFixed(2)}</p>
            <span className="mt-1 block h-1 overflow-hidden rounded bg-line"><span className="block h-full bg-primary" style={{ width: `${Math.min(100, (c.mine.rating / 2) * 100)}%` }} /></span>
          </>
        ) : <p className="text-center text-muted">–</p>}
      </div>
      <div className="flex flex-wrap justify-center gap-1 max-md:hidden">
        {Object.entries(c.moments).filter(([, n]) => n > 0).slice(0, 2).map(([k, n]) => (
          <span key={k} className={`rounded px-1.5 py-0.5 text-[10px] font-bold ring-1 ${k === "ace" ? "bg-warning/15 text-warning ring-warning/40" : k === "clutch" ? "bg-cyan/15 text-cyan ring-cyan/40" : "bg-primary/15 text-primary ring-primary/40"}`}>{CHIP[k] ?? k}×{n}</span>
        ))}
      </div>
      <p className="flex justify-center max-md:hidden">
        {c.clips > 0 && <span className="inline-flex items-center gap-1 rounded-full bg-error/10 px-2 py-0.5 text-xs font-bold text-error ring-1 ring-error/40"><Clapperboard size={12} aria-hidden="true" /> {c.clips}</span>}
      </p>
      {c.pending ? (
        unavailable || existing || (!canDownload && !importing) ? null : (
          <button type="button" onClick={download} disabled={importing}
            className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-full bg-primary px-3 py-1 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-60">
            {importing && <Loader2 size={12} className="animate-spin" aria-hidden="true" />}
            {importing ? t("ml.importing") : c.pending.state === "failed" ? t("ml.retry") : t("ml.download")}
          </button>
        )
      ) : (
        <ChevronRight size={16} className="text-muted transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
      )}
    </Wrap>
  );
}

export function MatchesClient() {
  const { id: accountId, ownsSession, sessionEpoch, profile } = useAccount();
  const [filter, setFilter] = useState<MatchFilter>("all");
  const [authed, setAuthed] = useState(false);
  const [demos, setDemos] = useState<DemoDto[]>([]);
  const [matches, setMatches] = useState<MatchListDto[]>([]);
  const [matchesLoaded, setMatchesLoaded] = useState(false);
  const [faceit, setFaceit] = useState<FaceitMatchDto[]>([]);
  const [autoHistory, setAutoHistory] = useState<{
    token: string;
    candidate: ReturnType<typeof newestFaceitImport>;
    unavailable: boolean;
    downloadsUnavailable: boolean;
  } | null>(null);
  const [autoNotice, setAutoNotice] = useState<{
    token: string;
    key: "ml.autoUnavailable" | "ml.autoFailed" | "ml.alreadyUploaded";
  } | null>(null);
  const [msg, setMsg] = useState<{ tone: "error" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<"all" | "faceit" | "other">("all");
  const [mapSel, setMapSel] = useState("all");
  const [order, setOrder] = useState<"new" | "old">("new");
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const t: T = useT();
  const format = useRegionalFormats();

  const refresh = useCallback(() => {
    const token = getToken();
    if (!token || document.hidden) return;
    const current = () => getToken() === token;
    listDemos().then((r) => { if (current()) setDemos((prev) => mergeDemos(prev, r.results)); }).catch(() => {});
    listMatches().then((r) => {
      if (current()) {
        setMatches(r.results);
        setMatchesLoaded(true);
      }
    }).catch(() => {});
    listFaceitMatches().then((r) => {
      if (!current()) return;
      setFaceit((prev) => mergeHistory(prev, r));
      setAutoHistory({
        token,
        candidate: newestFaceitImport(r),
        unavailable: r.linked && r.auto_import_enabled === false && r.results.some((match) => match.match_id === null),
        downloadsUnavailable: r.linked && r.downloads_available === false,
      });
    }).catch(() => {});
  }, []);

  useEffect(() => {
    const ok = !!getToken();
    setAuthed(ok);
    setDemos([]);
    setMatches([]);
    setMatchesLoaded(false);
    setFaceit([]);
    setAutoHistory(null);
    setAutoNotice(null);
    if (!ok) return;
    refresh();
    return refreshOnFocus(window, refresh);
  }, [refresh, sessionEpoch]);

  const onImport = useCallback((id: string) => {
    setFaceit((items) => items.map((f) => f.faceit_match_id === id ? { ...f, import_state: "importing", import_error: "" } : f));
  }, []);

  const autoId = autoHistory?.candidate?.id;
  const autoFinishedAt = autoHistory?.candidate?.finishedAt;
  const autoToken = autoHistory?.token;
  useEffect(() => {
    if (!accountId || !autoToken || !autoId || !autoFinishedAt || !navigator.locks) return;
    let active = true;
    const current = () => active && ownsSession(autoToken);
    if (!current()) return;
    const run = () => {
      if (document.hidden) return;
      const canStart = () => current() && !document.hidden;
      claimFaceitImport(accountId, autoFinishedAt, window.localStorage, navigator.locks, canStart, () => {
        setAutoNotice(null);
        return importFaceitMatch(autoId, true);
      }).then((result) => {
        if (!result || !current()) return;
        if (result.state === "importing") onImport(autoId);
        else {
          setAutoNotice({ token: autoToken, key: "ml.alreadyUploaded" });
          refresh();
        }
      }).catch((error: Error & { code?: string; status?: number }) => {
        if (!current()) return;
        const unavailable = error.code === "downloads_scope" || error.code === "auto_import_unavailable" || error.status === 403;
        setAutoNotice({ token: autoToken, key: unavailable ? "ml.autoUnavailable" : "ml.autoFailed" });
      });
    };
    run();
    document.addEventListener("visibilitychange", run);
    return () => {
      active = false;
      document.removeEventListener("visibilitychange", run);
    };
  }, [accountId, autoToken, autoId, autoFinishedAt, ownsSession, onImport, refresh]);

  const downloadsUnavailable = Boolean(autoHistory?.downloadsUnavailable && ownsSession(autoHistory.token));
  const autoStatus = downloadsUnavailable ? "ml.downloadsUnavailable" : autoNotice && ownsSession(autoNotice.token) ? autoNotice.key
    : autoHistory?.unavailable && ownsSession(autoHistory.token) ? "ml.autoUnavailable" : null;
  // Leave idle history alone. An accepted import moves from downloading to a local demo.
  const importing = faceit.some((f) => !f.match_id && f.import_state === "importing");
  useEffect(() => {
    if (!importing) return;
    let active = true;
    let busy = false;
    const tick = async () => {
      if (busy || document.hidden) return;
      busy = true;
      try {
        const { results, error } = await listFaceitMatches();
        if (!active || error) return;
        const inFlight = new Set(results.filter((f) => f.import_state === "importing").map((f) => f.faceit_match_id));
        const finished = faceit.some((f) => f.import_state === "importing" && !inFlight.has(f.faceit_match_id));
        if (!finished) {
          setFaceit(results);
        } else {
          const [nextDemos, nextMatches] = await Promise.all([listDemos(), listMatches()]);
          if (active) {
            setFaceit(results);
            setMatches(nextMatches.results);
            setDemos((prev) => mergeDemos(prev, nextDemos.results));
          }
        }
      } catch { /* Retry on the next active tick. */ }
      finally { busy = false; }
    };
    const timer = window.setInterval(tick, 10000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [importing, faceit]);

  const pendingIds = demos.filter((d) => !DONE.has(d.status)).map((d) => d.id).join(",");
  useEffect(() => {
    const token = getToken();
    if (!pendingIds || !token) return;
    const ids = pendingIds.split(",").map(Number);
    let cursor = 0;
    let delay = 2000;
    const previous = new Map<number, string>();
    const updates = createLiveRefresh({
      visible: () => !document.hidden && getToken() === token,
      fallbackMs: 2000,
      liveMs: 30_000,
      async refresh(signal) {
        try {
          const batch = ids.slice(cursor, cursor + 50);
          cursor = (cursor + batch.length) % ids.length;
          const { results } = await demoProgress(batch, signal);
          if (signal.aborted || getToken() !== token) return delay;
          const changed = results.some((d) => previous.get(d.id) !== d.status);
          results.forEach((d) => previous.set(d.id, d.status));
          delay = nextPollDelay(delay, changed);
          const byId = new Map(results.map((d) => [d.id, d]));
          const checked = new Set(batch);
          setDemos((all) => all.filter((d) => !checked.has(d.id) || byId.has(d.id))
            .map((d) => byId.has(d.id) ? { ...d, ...byId.get(d.id) } : d));
          if (results.some((d) => DONE.has(d.status))) refresh();
          return delay;
        } catch (error) {
          const failure = error as { status?: number; retryAfter?: number };
          delay = nextPollDelay(delay, false, failure);
          if (failure?.status === 429) throw failure;
          return delay;
        }
      },
    });
    const unsubscribe = subscribeLive((event) => updates.onLive(event, "demos"));
    updates.wake();
    document.addEventListener("visibilitychange", updates.wake);
    return () => {
      updates.close();
      unsubscribe();
      document.removeEventListener("visibilitychange", updates.wake);
    };
  }, [pendingIds, refresh]);

  async function handle(file: File | undefined) {
    if (!file) return;
    setMsg(null);
    if (!file.name.toLowerCase().endsWith(".dem")) return setMsg({ tone: "error", text: t("ml.errExt") });
    const head = new TextDecoder("latin1").decode(await file.slice(0, 8).arrayBuffer());
    if (head !== CS2_MAGIC) return setMsg({ tone: "error", text: t("ml.errMagic") });
    if (!authed) return setMsg({ tone: "info", text: t("ml.needLogin") });
    setBusy(true);
    try {
      const d = await uploadDemo(file);
      setDemos((all) => [d, ...all.filter((x) => x.id !== d.id)]);
      if (d.status === "analyzed") listMatches().then((r) => setMatches(r.results)).catch(() => {});
      setMsg({ tone: "info", text: d.status === "analyzed" ? t("ml.dup") : t("ml.parsing") });
    } catch (e) {
      setMsg({ tone: "error", text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }

  const cards: CardData[] = matches.map((m) => {
    const teams: [TeamInfo, TeamInfo] | null = m.teams?.length === 2 ? [m.teams[0], m.teams[1]] : null;
    return {
    meTeam: m.mine ? teams?.find((x) => x.players.includes(m.mine!.steamid)) : undefined,
    mine: m.mine,
    clips: m.clips,
    source: m.demo.source,
    href: `/matches/${m.id}`,
    map: m.map_name,
    teams,
    duration: m.duration_seconds,
    date: m.played_at ?? m.created_at,
    moments: m.top_highlights ?? {},
    };
  });
  for (const f of faceit) {
    if (f.match_id) continue;
    cards.push({
      href: `#${f.faceit_match_id}`, map: f.map, teams: null, duration: null,
      date: faceitMatchDate(f.finished_at), moments: {}, clips: 0, source: "faceit",
      mine: { kills: f.kills, deaths: f.deaths, assists: f.assists, rating: null },
      pending: { id: f.faceit_match_id, score: f.score, won: f.won, state: f.import_state, error: f.import_error },
    });
  }
  const sources = { all: cards.length, faceit: cards.filter((c) => c.source === "faceit").length };
  const maps = [...new Set(cards.map((c) => c.map).filter(Boolean))].sort();
  const shown = cards
    .filter((c) => filter === "all" || (filter === "ready" ? !c.pending : c.clips > 0))
    .filter((c) => (source === "all" || (source === "faceit") === (c.source === "faceit")) && (mapSel === "all" || c.map === mapSel))
    .sort((x, y) => {
      if (!x.date || !y.date) return Number(!x.date) - Number(!y.date);
      return (new Date(y.date).getTime() - new Date(x.date).getTime()) * (order === "new" ? 1 : -1);
    });
  const groups: { day: string; items: CardData[] }[] = [];
  for (const c of shown) {
    const day = c.date ? format.date(c.date, matchDateOptions(format.locale)) : "";
    const g = groups[groups.length - 1];
    if (g && g.day === day) g.items.push(c); else groups.push({ day, items: [c] });
  }
  const processing = demos.filter((d) => !d.match_id);
  const showSteamHelp = authed && matchesLoaded && source !== "faceit" && mapSel === "all"
    && processing.length === 0 && !cards.some((c) => c.source !== "faceit");

  return (
    <div className="space-y-5">
      <section aria-labelledby="up">
        {authed && cards.length > 0 && (
          <MatchOverview matches={matches} total={cards.length} name={profile?.faceit_nickname || profile?.username || ""}
            filter={filter} change={(next) => {
              setFilter(next);
              setMapSel("all");
              setSource("all");
              setClosed(new Set());
            }} />
        )}
        <h2 id="up" className="sr-only">{t("ml.upload")}</h2>
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); handle(e.dataTransfer.files[0]); }}
          className={`flex flex-wrap items-center gap-3 rounded-xl transition-colors ${cards.length ? "border border-dashed border-line px-4 py-2.5" : "card-glow p-5"} ${drag ? "bg-primary/10" : ""}`}
        >
          <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-primary/15 text-primary">
            {busy ? <Loader2 className="animate-spin motion-reduce:animate-none" aria-hidden="true" /> : <FileUp aria-hidden="true" />}
          </span>
          <div className="flex-1">
            <p className="text-sm font-semibold">{cards.length ? t("ml.upload") : t("ml.drop")}</p>
            {!cards.length && <p className="text-sm text-muted">{t("ml.dropX")}</p>}
          </div>
          {authed && <button type="button" onClick={refresh} className="rounded-lg px-3 py-2 text-sm font-semibold text-primary hover:bg-elevated">
            {t("ml.refresh")}
          </button>}
          <button onClick={() => input.current?.click()} disabled={busy}
            className="btn-primary rounded-xl px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60">
            {t("ml.choose")}
          </button>
          <input ref={input} type="file" accept=".dem" className="sr-only" aria-label={t("ml.chooseAria")} onChange={(e) => handle(e.target.files?.[0])} />
        </div>
        <div aria-live="polite">
          {msg && <p className={`mt-3 text-sm ${msg.tone === "error" ? "text-error" : "text-cyan"}`}>{msg.text}</p>}
          {autoStatus && <p className="mt-2 text-xs text-muted">{t(autoStatus)}</p>}
        </div>
        {!authed && (
          <Link href="/login" className="inline-flex items-center gap-2 text-sm font-semibold text-primary hover:underline">
            <LogIn size={16} /> {t("ml.signIn")}
          </Link>
        )}
      </section>

      {processing.length > 0 && (
        <section aria-labelledby="proc">
          <h2 id="proc" className="mb-3 font-semibold">{t("ml.processing")}</h2>
          <ul className="space-y-2">
            {processing.map((d) => (
              <li key={d.id} className="card flex items-center gap-4 p-3">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{d.original_name}</p>
                  {d.status === "failed" && <p className="text-xs text-error">{d.error}</p>}
                </div>
                <StatusPill status={d.status} />
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="list">
        <h2 id="list" className="sr-only">{t("ml.yours")}</h2>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div role="tablist" aria-label={t("ml.yours")} className="flex gap-1 rounded-full bg-surface p-1 ring-1 ring-line">
            {([["all", t("ml.all"), sources.all], ["faceit", t("ml.faceit"), sources.faceit], ["other", t("ml.other"), sources.all - sources.faceit]] as const).map(([id, label, n]) => (
              <button key={id} role="tab" aria-selected={source === id} onClick={() => setSource(id)}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold transition-colors ${source === id ? "bg-line text-ink" : "text-muted hover:text-ink"}`}>
                {label} <span className="ml-1 text-xs opacity-70">{n}</span>
              </button>
            ))}
          </div>
          <div className="ml-auto flex flex-wrap gap-2">
            <label className="flex items-center gap-2 rounded-xl bg-surface px-3 py-1.5 text-sm ring-1 ring-line">
              <span className="text-muted">{t("ml.map")}</span>
              <select value={mapSel} onChange={(e) => setMapSel(e.target.value)} className="bg-transparent font-semibold outline-none">
                <option value="all" className="bg-surface">{t("ml.allMaps")}</option>
                {maps.map((m) => <option key={m} value={m} className="bg-surface">{mapLabel(m)}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-2 rounded-xl bg-surface px-3 py-1.5 text-sm ring-1 ring-line">
              <span className="text-muted">{t("ml.sort")}</span>
              <select value={order} onChange={(e) => setOrder(e.target.value as "new" | "old")} className="bg-transparent font-semibold outline-none">
                <option value="new" className="bg-surface">{t("ml.newest")}</option>
                <option value="old" className="bg-surface">{t("ml.oldest")}</option>
              </select>
            </label>
          </div>
        </div>

        <div className="overflow-hidden rounded-2xl border border-line bg-surface">
          <div className="grid grid-cols-[minmax(0,1.6fr)_130px_110px_110px_90px_150px] gap-3 border-b border-line px-4 py-2.5 text-xs text-muted max-md:hidden">
            <span>{t("ml.colMap")}</span><span className="text-center">{t("ml.colKda")}</span><span className="text-center">{t("ml.colRating")}</span>
            <span className="text-center">{t("ml.colMoments")}</span><span className="text-center">{t("ml.colClips")}</span><span />
          </div>
          {groups.length === 0 && (
            <div className="mx-auto max-w-xl space-y-2 p-6 text-center text-sm text-muted">
              <p>{t("ml.empty")}</p>
              {showSteamHelp && <>
                <p>{t("ml.steamEmpty")}</p>
                <p>{t("ml.steamImportHelp")}</p>
              </>}
            </div>
          )}
          {groups.map((g) => (
            <div key={g.day}>
              <button type="button" onClick={() => setClosed((p) => { const n = new Set(p); if (!n.delete(g.day)) n.add(g.day); return n; })}
                aria-expanded={!closed.has(g.day)}
                className="flex w-full items-center gap-2 border-b border-line bg-elevated/40 px-4 py-2 text-sm">
                <ChevronDown size={14} className={`transition-transform ${closed.has(g.day) ? "-rotate-90" : ""}`} aria-hidden="true" />
                {g.day && <b>{g.day}</b>}<span className="text-xs text-muted">{g.day && "· "}{t("ml.nGames", { n: g.items.length })}</span>
              </button>
              {!closed.has(g.day) && g.items.map((c) => <MatchRow key={c.href} c={c} canDownload={!downloadsUnavailable} onImport={onImport} onExisting={refresh} />)}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
