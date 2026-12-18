"use client";

import { playbackDelay, nextPollMs } from "@/lib/playbackRetry";
import { LogoPreview } from "./LogoPicker";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Clapperboard, Download, Loader2, Play, RotateCcw, SlidersHorizontal, X } from "lucide-react";
import { getMe, getToken, listClips, requestClip, type Clip, type ClipOptions, type MontageSource } from "@/lib/api";
import { DEFAULT_OPTIONS, clipCost, type ClipTarget } from "@/lib/clipOptions";
import { isClipSessionCurrent, queueMissingClips, renderRequestErrorKey, renderStoredErrorKey, type ClipSession } from "@/lib/clipQueue";
import { sourceRoundCount } from "@/lib/montageSources";
import { weaponName } from "@/lib/weapons";
import { LANGS, useI18n, useT, type Key } from "@/lib/i18n";
import { createLiveRefresh, subscribeLive } from "@/lib/live";
import { useAccount } from "./AppShell";
import { ClipDialog } from "./ClipDialog";

type Kind = Clip["kind"];

interface ClipsCtx {
  enabled: boolean;
  clips: Clip[];
  find: (kind: Kind, round: number, steamid: string) => Clip | undefined;
  findMontage: (rounds: number[], steamid: string, allKills?: boolean) => Clip | undefined;
  openDialog: (target: ClipTarget) => void;
  recordAll: (rounds: number[], steamid: string) => Promise<void>;
  credits: number | null;
  linkedSteamId: string | null;
  lastMontage: Clip | null;
  play: (clip: Clip) => void;
  error: string | null;
}

const Ctx = createContext<ClipsCtx>({
  enabled: false,
  clips: [],
  find: () => undefined,
  findMontage: () => undefined,
  openDialog: () => {},
  recordAll: async () => {},
  credits: null,
  linkedSteamId: null,
  lastMontage: null,
  play: () => {},
  error: null,
});
export const useClips = () => useContext(Ctx);

type ClipsProviderProps = { matchId: string; enabled: boolean; children: ReactNode };

export function ClipsProvider(props: ClipsProviderProps) {
  const { sessionEpoch } = useAccount();
  return <MatchClips key={`${props.matchId}:${sessionEpoch}:${props.enabled}`} {...props} />;
}

/** Loads a match's clips, polls while any is being rendered, and hosts the video player. */
function MatchClips({ matchId, enabled, children }: ClipsProviderProps) {
  const router = useRouter();
  const t = useT();
  const [clips, setClips] = useState<Clip[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<Clip | null>(null);
  const [dialog, setDialog] = useState<ClipTarget | null>(null);
  const [credits, setCredits] = useState<number | null>(null);
  const [linkedSteamId, setLinkedSteamId] = useState<string | null>(null);
  const [lastMontage, setLastMontage] = useState<Clip | null>(null);

  const liveSession = useRef<ClipSession | null>(null);
  const revision = useRef(0);
  const pending = useRef(false);

  useEffect(() => {
    const token = getToken();
    if (!enabled || !token) return;
    let active = true;
    const initialVersion = revision.current;
    getMe().then((me) => {
      if (!active || getToken() !== token) return;
      if (initialVersion === revision.current) setCredits(me.credits);
      setLinkedSteamId(me.steam_id);
    }).catch(() => {});
    let last = "", unchanged = 0;
    const updates = createLiveRefresh({
      visible: () => !document.hidden && navigator.onLine && getToken() === token,
      fallbackMs: 15000,
      liveMs: 30_000,
      shouldPoll: () => pending.current,
      async refresh(signal) {
        const version = revision.current;
        const result = await listClips(matchId, signal);
        if (!signal.aborted && getToken() === token && revision.current === version) {
          pending.current = result.some((clip) => clip.status === "queued" || clip.status === "rendering");
          setClips(result);
        }
        const signature = result.map(c => c.id + ":" + c.status).join(",");
        unchanged = signature === last ? unchanged + 1 : 0;
        last = signature;
        return nextPollMs(result.some(c => c.status === "rendering"), unchanged);
      },
    });
    liveSession.current = { token, wake: updates.wake };
    const unsubscribe = subscribeLive((event) => updates.onLive(event, "clips"));
    updates.wake();
    document.addEventListener("visibilitychange", updates.wake);
    window.addEventListener("online", updates.wake);
    return () => {
      active = false;
      liveSession.current = null;
      updates.close();
      unsubscribe();
      document.removeEventListener("visibilitychange", updates.wake);
      window.removeEventListener("online", updates.wake);
    };
  }, [enabled, matchId]);

  const find = useCallback(
    (kind: Kind, round: number, steamid: string) =>
      // Newest first: a re-request with other options replaces the older clip in the UI.
      [...clips].reverse().find((c) => !c.options.weapon && c.kind === kind && c.round_number === round && c.steamid === steamid),
    [clips],
  );

  const findMontage = useCallback(
    (rounds: number[], steamid: string, allKills = false) => {
      if (allKills) return [...clips].reverse().find((c) => !c.options.weapon && c.kind === "montage" && !c.sources?.length && c.steamid === steamid && c.all_kills);
      const key = [...rounds].sort((a, b) => a - b).join(",");
      // Newest first, so a retried montage replaces the failed one.
      return [...clips].reverse().find((c) => !c.options.weapon && c.kind === "montage" && !c.sources?.length && c.steamid === steamid && !c.all_kills && c.rounds.join(",") === key);
    },
    [clips],
  );

  /** Returns an error message, or null once the clip is queued (and the price is taken from the balance). */
  const submit = useCallback(
    async (target: ClipTarget, options: ClipOptions, montage?: { sources: MontageSource[]; quote: string }): Promise<string | null> => {
      const session = liveSession.current;
      if (!isClipSessionCurrent(session, liveSession.current, getToken())) return t("ml.needLogin");
      const current = () => isClipSessionCurrent(session, liveSession.current, getToken());
      setError(null);
      try {
        const body = montage
          ? { kind: "montage" as const, steamid: target.steamid, options, ...montage }
          : target.kind === "montage"
          ? { kind: target.kind, ...(target.allKills ? { all_kills: true } : { rounds: target.rounds }), steamid: target.steamid, options }
          : { kind: target.kind, round_number: target.round, steamid: target.steamid, options };
        const anchor = montage ? String(montage.sources[0].match_id) : matchId;
        const c = await requestClip(anchor, body);
        if (!current()) return null;
        if (anchor === matchId) {
          revision.current++;
          pending.current ||= c.status === "queued" || c.status === "rendering";
          setClips((cs) => [...cs.filter((x) => x.id !== c.id), c]);
          if (montage) setLastMontage(c);
          session.wake();
        } else {
          router.push(`/matches/${anchor}#clip-versions`);
        }
        const version = revision.current;
        getMe().then((me) => { if (current() && version === revision.current) setCredits(me.credits); }).catch(() => {});
        return null;
      } catch (e) {
        if (!current()) return null;
        const failure = e as Error & { code?: string };
        const key = renderRequestErrorKey(failure);
        if (key) return t(key);
        if (montage && failure.code === "quote_required") return t("mont.multiQuoteChanged");
        if (montage && failure.code === "demo_expired") return t("mont.multiExpired");
        return failure.message;
      }
    },
    [matchId, router, t],
  );

  /** Queue a default-options moment clip for each round that has none yet; stops at the first refusal (balance, queue limit). */
  const recordAll = useCallback(
    async (rounds: number[], steamid: string) => {
      const session = liveSession.current;
      const current = () => isClipSessionCurrent(session, liveSession.current, getToken());
      if (!current()) return;
      setError(null);
      const error = await queueMissingClips(
        rounds,
        current,
        (round) => {
          const status = find("moment", round, steamid)?.status;
          return !status || status === "failed";
        },
        (round) => submit({ kind: "moment", round, rounds: [round], steamid }, DEFAULT_OPTIONS),
      );
      if (error && current()) setError(error);
    },
    [find, submit],
  );

  return (
    <Ctx.Provider value={{ enabled, clips, find, findMontage, openDialog: setDialog, recordAll, credits, linkedSteamId, lastMontage, play: setPlaying, error }}>
      {children}
      {dialog && (
        <ClipDialog preview={!enabled} target={dialog} credits={credits} onClose={() => setDialog(null)}
          onSubmit={async (options, montage) => {
            const session = liveSession.current;
            const err = await submit(dialog, options, montage);
            if (!err && isClipSessionCurrent(session, liveSession.current, getToken())) setDialog(null);
            return err;
          }} />
      )}
      {playing && <ClipPlayer key={playing.id} initial={playing} matchId={matchId} clipId={playing.id} title={clipTitle(playing, t)} onClose={() => setPlaying(null)} />}
    </Ctx.Provider>
  );
}

/** One control per clip: make → queued/rendering → watch, or retry after a failure. */
export function ClipButton({ kind, round, steamid, className = "" }: { kind: Kind; round: number; steamid: string; className?: string }) {
  const { enabled, find, openDialog } = useClips();
  if (!enabled || !steamid) return null;
  const clip = find(kind, round, steamid);
  return <ClipControl clip={clip} onMake={() => openDialog({ kind, round, rounds: [round], steamid, initialOptions: clip?.options })} className={className} />;
}

/** Queues every listed moment at default settings after showing the total price. */
export function RecordAllButton({ rounds, steamid, className = "" }: { rounds: number[]; steamid: string; className?: string }) {
  const t = useT();
  const { enabled, find, recordAll, credits } = useClips();
  const [busy, setBusy] = useState(false);
  if (!enabled || !steamid) return null;
  const todo = rounds.filter((r) => { const c = find("moment", r, steamid); return !c || c.status === "failed"; });
  if (!todo.length) return null;
  const price = todo.length * clipCost("moment", DEFAULT_OPTIONS);
  return (
    <button type="button" disabled={busy || (credits !== null && credits < price)}
      title={credits !== null && credits < price ? t("rec.nocredit") : undefined}
      onClick={async () => {
        if (!window.confirm(t("rec.confirm", { n: todo.length, p: price }))) return;
        setBusy(true);
        await recordAll(todo, steamid);
        setBusy(false);
      }}
      className={`inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-primary/85 disabled:opacity-50 ${className}`}>
      {busy ? <Loader2 size={14} className="animate-spin" aria-hidden="true" /> : <Clapperboard size={14} aria-hidden="true" />}
      {t("rec.all", { n: todo.length, p: price })}
    </button>
  );
}

export function MontageButton({ rounds, steamid, className = "", makeLabel, allKills = false }: { rounds: number[]; steamid: string; className?: string; makeLabel?: Key; allKills?: boolean }) {
  const { enabled, findMontage, openDialog } = useClips();
  if (!steamid || !rounds.length || (!enabled && allKills)) return null;
  const clip = findMontage(rounds, steamid, allKills);
  return <ClipControl clip={clip} onMake={() => openDialog({ kind: "montage", round: 0, rounds, steamid, allKills, initialOptions: clip?.options })}
    className={className} makeLabel={makeLabel ?? "mont.make"} />;
}

function ClipControl({ clip, onMake, className = "", makeLabel = "clip.make" }: { clip?: Clip; onMake: () => void; className?: string; makeLabel?: Key }) {
  const t = useT();
  const { play } = useClips();
  const base = `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${className}`;

  if (clip?.status === "ready" && clip.url) {
    return (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        <button type="button" onClick={() => play(clip)} className={`${base} bg-primary text-white hover:bg-primary/85`}>
          <Play size={14} aria-hidden="true" /> {t("clip.watch")}
          {clip.duration_s ? <span className="font-mono opacity-80">{Math.round(clip.duration_s)}s</span> : null}
        </button>
        <button type="button" onClick={onMake} className={`${base} bg-elevated text-ink ring-1 ring-line hover:ring-primary`}>
          <SlidersHorizontal size={14} aria-hidden="true" /> {t("studio.remix")}
        </button>
      </span>
    );
  }
  if (clip && (clip.status === "queued" || clip.status === "rendering")) {
    return (
      <span role="status" className={`${base} bg-elevated text-muted ring-1 ring-line`}>
        <Loader2 size={14} className="animate-spin" aria-hidden="true" />
        {t(clip.status === "queued" ? "clip.queued" : "clip.rendering")}
      </span>
    );
  }
  const failed = clip?.status === "failed";
  const storageError = failed ? renderStoredErrorKey(clip.error) : undefined;
  return (
    <button type="button" onClick={onMake}
      title={storageError ? t(storageError) : failed ? clip.error : undefined}
      aria-description={storageError ? t(storageError) : undefined}
      className={`${base} ${failed ? "bg-error/15 text-error hover:bg-error/25" : "bg-elevated text-ink ring-1 ring-line hover:ring-primary"} `}>
      {failed ? <RotateCcw size={14} aria-hidden="true" /> : <Clapperboard size={14} aria-hidden="true" />}
      {t(failed ? "clip.retry" : makeLabel)}
    </button>
  );
}

const templateLabels: Record<ClipOptions["template"], Key> = {
  classic: "studio.classic", pulse: "studio.pulse", cinema: "studio.cinema", hype: "studio.hype", square: "studio.square",
};

export function ClipVersions() {
  const { t } = useI18n();
  const format = useRegionalFormats();
  const { clips, play, lastMontage } = useClips();
  const versions = useRef<HTMLDetailsElement>(null);
  const hasClips = clips.length > 0;
  useEffect(() => {
    const panel = versions.current;
    if (!panel || (!lastMontage && window.location.hash !== "#clip-versions")) return;
    panel.open = true;
    panel.scrollIntoView();
  }, [hasClips, lastMontage]);
  if (!hasClips) return null;

  const date = (value: string) => format.date(value);
  return (
    <details ref={versions} id="clip-versions" className="card scroll-mt-32 sm:scroll-mt-24 p-4">
      <summary className="cursor-pointer text-sm font-semibold">{t("studio.versions", { n: clips.length })}</summary>
      <ul className="mt-3 max-h-72 divide-y divide-line overflow-y-auto">
        {[...clips].sort((a, b) => b.id - a.id).map((clip) => {
          const storageError = clip.status === "failed" ? renderStoredErrorKey(clip.error) : undefined;
          const source = clip.kind === "montage"
            ? clip.sources?.length
              ? t("mont.multiCount", { m: clip.sources.length, n: sourceRoundCount(clip.sources) })
              : clip.all_kills ? t("mont.all") : clip.rounds.map((round) => `R${round}`).join(", ")
            : `${t("clip.round")} ${clip.round_number}`;
          return (
            <li key={clip.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0">
                <p className="text-sm font-semibold">{clip.player_name} · {t(templateLabels[clip.options.template ?? "classic"])}</p>
                <p className="text-xs text-muted">
                  {source}
                  {clip.options.weapon && ` · ${weaponName(clip.options.weapon)}`}
                  {" · "}{clip.options.format === "4:3-stretched" ? t("dlg.stretch43") : clip.options.format ?? DEFAULT_OPTIONS.format} · {clip.options.quality ?? DEFAULT_OPTIONS.quality} · {clip.options.fps ?? DEFAULT_OPTIONS.fps} FPS
                  {clip.options.broadcast_hud && ` · ${t("studio.broadcast")} · ${LANGS[clip.options.hud_lang ?? "en"]}`}
                  {clip.options.broadcast_hud && clip.options.hud_palette && ` · ${t(`hud.${clip.options.hud_palette}`)}`}
                  {clip.options.logo_mark && <span className="ml-2 inline-block h-5 w-5 align-middle"><LogoPreview value={clip.options.logo_mark} /></span>}
                  {(clip.options.intro_text || clip.options.outro_text || clip.options.logo_text) && (
                    <bdi className="break-all"> · {[clip.options.intro_text, clip.options.outro_text, clip.options.logo_text].filter(Boolean).join(" · ")}</bdi>
                  )}
                  {clip.options.beat && ` · ${t("studio.beat")}`}
                  {clip.options.victim_pov && ` · ${t("dlg.opp")}`}
                  { ` · ${date(clip.created_at)}`}
                </p>
                {storageError && <p className="mt-1 text-xs text-error">{t(storageError)}</p>}
              </div>
              {clip.status === "ready" ? (
                <button type="button" onClick={() => play(clip)} className="inline-flex items-center gap-1.5 rounded-lg bg-elevated px-3 py-1.5 text-xs font-semibold ring-1 ring-line hover:ring-primary"
                  aria-label={`${t("clip.watch")} · ${clip.player_name} · ${t(templateLabels[clip.options.template ?? "classic"])} · ${date(clip.created_at)}`}>
                  <Play size={14} aria-hidden="true" /> {t("clip.watch")}
                </button>
              ) : <span className="text-xs text-muted">{t(clip.status === "queued" ? "clip.queued" : clip.status === "rendering" ? "clip.rendering" : "studio.failed")}</span>}
            </li>
          );
        })}
      </ul>
    </details>
  );
}

function clipTitle(clip: Clip, t: ReturnType<typeof useT>) {
  const scope = clip.kind === "montage"
    ? t(clip.all_kills ? "mont.all" : clip.sources?.length ? "mont.multi" : "mont.title")
    : `${t("clip.round")} ${clip.round_number}`;
  return clip.options.weapon
    ? `${clip.player_name} · ${scope} · ${weaponName(clip.options.weapon)}`
    : `${clip.player_name} · ${scope}`;
}

export function ClipPlayer({ matchId, clipId, title, onClose, initial }: {
  initial?: Clip;
  matchId: string;
  clipId: number;
  title: string;
  onClose: () => void;
}) {
  const { t, lang } = useI18n();
  const [playback, setPlayback] = useState<{ status: "loading" | "error" | "waiting" | "signin" } | { status: "ready"; url: string; format?: ClipOptions["format"] }>(
    initial?.id === clipId && initial.status === "ready" && initial.url
      ? { status: "ready", url: initial.url, format: initial.options.format } : { status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const resume = useRef(0);
  const failures = useRef(0);
  const [session] = useState(getToken);
  const [delay, setDelay] = useState(0);
  const renew = () => {
    failures.current = 0;
    setDelay(0);
    setPlayback({ status: "loading" });
    setAttempt(previous => previous + 1);
  };
  function retry(status = 0, seconds = 0) {
    const wait = playbackDelay(status, failures.current++, seconds);
    if (wait === null || !session || getToken() !== session) {
      setPlayback({ status: status === 401 ? "signin" : "error" });
      return;
    }
    setPlayback({ status: "waiting" });
    setDelay(wait);
    setAttempt(previous => previous + 1);
  }
  useEffect(() => {
    if (!attempt && initial?.id === clipId && initial.status === "ready" && initial.url) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && session && getToken() === session;
    const timer = setTimeout(async () => {
      if (!current()) return;
      try {
        const fresh = await listClips(matchId, controller.signal);
        const clip = fresh.find(item => item.id === clipId && item.status === "ready");
        if (current()) setPlayback(clip?.url ? { status: "ready", url: clip.url, format: clip.options.format } : { status: "error" });
      } catch (error) {
        const e = error as { status?: number; retryAfter?: number };
        if (current()) retry(e.status, e.retryAfter);
      }
    }, delay);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [attempt, delay, clipId, matchId, session, initial?.id]);
  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    return () => node?.close();
  }, []);
  return (
    <dialog ref={dialog} aria-label={title} onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}
      className="fixed inset-0 m-auto w-[calc(100%-1rem)] max-w-5xl overflow-hidden rounded-2xl border border-line bg-surface p-0 text-ink backdrop:bg-black/80 backdrop:backdrop-blur-sm">
      <div>
        {playback.status === "ready" ? (
          <video src={playback.url} controls autoPlay playsInline onError={() => retry()}
            onTimeUpdate={event => { if (!event.currentTarget.error) resume.current = event.currentTarget.currentTime; }}
            onLoadedMetadata={event => {
              if (resume.current > 0 && resume.current < event.currentTarget.duration) event.currentTarget.currentTime = resume.current;
            }}
            className={`mx-auto max-h-[75dvh] w-full bg-black object-contain ${playback.format === "1:1" ? "aspect-square max-w-[75dvh]" : ""}`} />
        ) : (
          <div className="grid min-h-40 place-content-center gap-3 p-5 text-center">
            <p role="status" className="text-sm text-muted">{playback.status === "waiting" ? (lang === "uz" ? "Video avtomatik qayta yuklanadi…" : "Retrying playback automatically…")
              : playback.status === "signin" ? t("set.needLogin") : playback.status === "loading" ? t("mont.multiLoading") : t("studio.playbackError")}</p>
            {playback.status === "error" && <button type="button" className="rounded-lg bg-elevated px-3 py-2 text-sm ring-1 ring-line" onClick={renew}>{t("studio.refreshLink")}</button>}
          </div>
        )}
        <div className="flex items-center gap-3 px-4 py-3">
          <p className="min-w-0 flex-1 truncate font-semibold">{title}</p>
          {playback.status === "ready" && <a href={playback.url} download={`demolens-clip-${clipId}.mp4`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-elevated px-3 py-1.5 text-sm ring-1 ring-line hover:ring-primary">
            <Download size={15} aria-hidden="true" /> {t("clip.download")}
          </a>}
          {playback.status === "ready" && <button type="button" onClick={renew} title={t("studio.refreshLink")}
            aria-label={t("studio.refreshLink")} className="grid h-8 w-8 place-items-center rounded-lg hover:bg-elevated">
            <RotateCcw size={16} aria-hidden="true" />
          </button>}
          <button type="button" onClick={onClose} aria-label={t("clip.close")}
            className="grid h-8 w-8 place-items-center rounded-lg hover:bg-elevated">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
      </div>
    </dialog>
  );
}

export function ClipError() {
  const { error } = useClips();
  return error ? <p role="alert" className="text-sm text-error">{error}</p> : null;
}
