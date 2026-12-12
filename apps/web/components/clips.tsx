"use client";

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Clapperboard, Download, Loader2, Play, RotateCcw, X } from "lucide-react";
import { getMe, listClips, requestClip, type Clip, type ClipOptions } from "@/lib/api";
import { DEFAULT_OPTIONS, clipCost, type ClipTarget } from "@/lib/clipOptions";
import { useT, type Key } from "@/lib/i18n";
import { ClipDialog } from "./ClipDialog";

type Kind = Clip["kind"];

interface ClipsCtx {
  enabled: boolean;
  find: (kind: Kind, round: number, steamid: string) => Clip | undefined;
  findMontage: (rounds: number[], steamid: string, allKills?: boolean) => Clip | undefined;
  openDialog: (target: ClipTarget) => void;
  recordAll: (rounds: number[], steamid: string) => Promise<void>;
  credits: number | null;
  play: (clip: Clip) => void;
  error: string | null;
}

const Ctx = createContext<ClipsCtx>({
  enabled: false,
  find: () => undefined,
  findMontage: () => undefined,
  openDialog: () => {},
  recordAll: async () => {},
  credits: null,
  play: () => {},
  error: null,
});
export const useClips = () => useContext(Ctx);

/** Loads a match's clips, polls while any is being rendered, and hosts the video player. */
export function ClipsProvider({ matchId, enabled, children }: { matchId: string; enabled: boolean; children: ReactNode }) {
  const [clips, setClips] = useState<Clip[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState<Clip | null>(null);
  const [dialog, setDialog] = useState<ClipTarget | null>(null);
  const [credits, setCredits] = useState<number | null>(null);

  useEffect(() => {
    if (enabled) getMe().then((me) => setCredits(me.credits)).catch(() => {});
  }, [enabled]);

  const refresh = useCallback(() => listClips(matchId).then(setClips).catch(() => {}), [matchId]);
  useEffect(() => {
    if (enabled) refresh();
  }, [enabled, refresh]);

  const pending = clips.some((c) => c.status === "queued" || c.status === "rendering");
  useEffect(() => {
    if (!enabled || !pending) return;
    const h = setInterval(refresh, 4000);
    return () => clearInterval(h);
  }, [enabled, pending, refresh]);

  const find = useCallback(
    (kind: Kind, round: number, steamid: string) =>
      // Newest first: a re-request with other options replaces the older clip in the UI.
      [...clips].reverse().find((c) => c.kind === kind && c.round_number === round && c.steamid === steamid),
    [clips],
  );

  const findMontage = useCallback(
    (rounds: number[], steamid: string, allKills = false) => {
      if (allKills) return [...clips].reverse().find((c) => c.kind === "montage" && c.steamid === steamid && c.all_kills);
      const key = [...rounds].sort((a, b) => a - b).join(",");
      // Newest first, so a retried montage replaces the failed one.
      return [...clips].reverse().find((c) => c.kind === "montage" && c.steamid === steamid && !c.all_kills && c.rounds.join(",") === key);
    },
    [clips],
  );

  /** Returns an error message, or null once the clip is queued (and the price is taken from the balance). */
  const submit = useCallback(
    async (target: ClipTarget, options: ClipOptions): Promise<string | null> => {
      setError(null);
      try {
        const body = target.kind === "montage"
          ? { kind: target.kind, ...(target.allKills ? { all_kills: true } : { rounds: target.rounds }), steamid: target.steamid, options }
          : { kind: target.kind, round_number: target.round, steamid: target.steamid, options };
        const c = await requestClip(matchId, body);
        setClips((cs) => [...cs.filter((x) => x.id !== c.id), c]);
        getMe().then((me) => setCredits(me.credits)).catch(() => {});
        return null;
      } catch (e) {
        return (e as Error).message;
      }
    },
    [matchId],
  );

  /** Queue a default-options moment clip for each round that has none yet; stops at the first refusal (balance, queue limit). */
  const recordAll = useCallback(
    async (rounds: number[], steamid: string) => {
      setError(null);
      for (const round of rounds) {
        if (find("moment", round, steamid)?.status && find("moment", round, steamid)?.status !== "failed") continue;
        const err = await submit({ kind: "moment", round, rounds: [round], steamid }, DEFAULT_OPTIONS);
        if (err) { setError(err); return; }
      }
    },
    [find, submit],
  );

  return (
    <Ctx.Provider value={{ enabled, find, findMontage, openDialog: setDialog, recordAll, credits, play: setPlaying, error }}>
      {children}
      {dialog && (
        <ClipDialog target={dialog} credits={credits} onClose={() => setDialog(null)}
          onSubmit={async (options) => {
            const err = await submit(dialog, options);
            if (!err) setDialog(null);
            return err;
          }} />
      )}
      {playing && <ClipPlayer clip={playing} onClose={() => setPlaying(null)} />}
    </Ctx.Provider>
  );
}

/** One control per clip: make → queued/rendering → watch, or retry after a failure. */
export function ClipButton({ kind, round, steamid, className = "" }: { kind: Kind; round: number; steamid: string; className?: string }) {
  const { enabled, find, openDialog } = useClips();
  if (!enabled || !steamid) return null;
  return <ClipControl clip={find(kind, round, steamid)} onMake={() => openDialog({ kind, round, rounds: [round], steamid })} className={className} />;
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
  if (!enabled || !steamid || !rounds.length) return null;
  return <ClipControl clip={findMontage(rounds, steamid, allKills)} onMake={() => openDialog({ kind: "montage", round: 0, rounds, steamid, allKills })}
    className={className} makeLabel={makeLabel ?? "mont.make"} />;
}

function ClipControl({ clip, onMake, className = "", makeLabel = "clip.make" }: { clip?: Clip; onMake: () => void; className?: string; makeLabel?: Key }) {
  const t = useT();
  const { play } = useClips();
  const base = `inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${className}`;

  if (clip?.status === "ready" && clip.url) {
    return (
      <button type="button" onClick={() => play(clip)} className={`${base} bg-primary text-white hover:bg-primary/85`}>
        <Play size={14} aria-hidden="true" /> {t("clip.watch")}
        {clip.duration_s ? <span className="font-mono opacity-80">{Math.round(clip.duration_s)}s</span> : null}
      </button>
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
  return (
    <button type="button" onClick={onMake}
      title={failed ? clip?.error : undefined}
      className={`${base} ${failed ? "bg-error/15 text-error hover:bg-error/25" : "bg-elevated text-ink ring-1 ring-line hover:ring-primary"} `}>
      {failed ? <RotateCcw size={14} aria-hidden="true" /> : <Clapperboard size={14} aria-hidden="true" />}
      {t(failed ? "clip.retry" : makeLabel)}
    </button>
  );
}

function ClipPlayer({ clip, onClose }: { clip: Clip; onClose: () => void }) {
  const t = useT();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const title = clip.kind === "montage"
    ? `${clip.player_name} · ${t("mont.title")} (${clip.rounds.map((r) => `R${r}`).join(", ")})`
    : `${clip.player_name} · ${t("clip.round")} ${clip.round_number}`;
  return (
    <div role="dialog" aria-modal="true" aria-label={title} onClick={onClose}
      className="fixed inset-0 z-50 grid place-items-center bg-black/80 p-4 backdrop-blur-sm">
      <div onClick={(e) => e.stopPropagation()} className="w-full max-w-5xl overflow-hidden rounded-2xl border border-line bg-surface">
        <video src={clip.url ?? undefined} controls autoPlay playsInline className="aspect-video w-full bg-black" />
        <div className="flex items-center gap-3 px-4 py-3">
          <p className="min-w-0 flex-1 truncate font-semibold">{title}</p>
          <a href={clip.url ?? "#"} download={`demolens-${clip.kind === "montage" ? "montage" : `r${clip.round_number}`}-${clip.player_name}.mp4`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-elevated px-3 py-1.5 text-sm ring-1 ring-line hover:ring-primary">
            <Download size={15} aria-hidden="true" /> {t("clip.download")}
          </a>
          <button type="button" onClick={onClose} aria-label={t("clip.close")}
            className="grid h-8 w-8 place-items-center rounded-lg hover:bg-elevated">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function ClipError() {
  const { error } = useClips();
  return error ? <p role="alert" className="text-sm text-error">{error}</p> : null;
}
