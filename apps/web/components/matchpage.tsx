"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, Clapperboard, Clock, Crosshair, Film, Flame, Scissors, Share2, Sparkles, Target, Zap } from "lucide-react";
import { mapLabel, prettyTeam, sides } from "@/lib/data";
import { useI18n, useT, type Key } from "@/lib/i18n";
import { bestMoments, fmtDuration, MOMENT_LABEL, type Moment } from "@/lib/moments";
import { AUTO_MONTAGE_ROUNDS, MAX_MONTAGE_ROUNDS, strongestRounds } from "@/lib/clipOptions";
import type { MatchView } from "@/lib/types";
import { ClipButton, MontageButton, RecordAllButton, useClips } from "./clips";
import { TrainingScene } from "./TrainingScene";
import { Replay2D } from "./Replay2D";
import { VerificationBadge } from "./match";

/* ---------- abstract map backdrop (our own art, no Valve assets) ---------- */
const MAP_TINT: Record<string, [string, string]> = {
  de_dust2: ["#7c5a2a", "#2a1d5c"],
  de_mirage: ["#8a5a2b", "#1e3a5f"],
  de_inferno: ["#7a2e1f", "#3b1c5c"],
  de_anubis: ["#2f6b5a", "#2a1d5c"],
  de_nuke: ["#3a5f7a", "#1b2340"],
  de_ancient: ["#3f6b2f", "#1e2b3f"],
  de_overpass: ["#4a5f6b", "#2a1d5c"],
  de_train: ["#5a4a3a", "#1e2b3f"],
};

export function MapBackdrop({ map, className = "" }: { map: string; className?: string }) {
  const [a, b] = MAP_TINT[map] ?? ["#2a1d5c", "#0e3a47"];
  return (
    <div className={`absolute inset-0 ${className}`} aria-hidden="true">
      <div className="absolute inset-0" style={{ background: `linear-gradient(120deg, ${a} 0%, ${b} 55%, #0b0f1a 100%)` }} />
      <svg viewBox="0 0 800 220" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 h-full w-full opacity-40">
        <g fill="none" stroke="#F9FAFB" strokeOpacity=".18" strokeWidth="2">
          <path d="M40 200 L40 110 L160 110 L160 40 L360 40 L360 90 L560 90 L560 20 L760 20 L760 200 Z" />
          <path d="M160 110 L260 110 L260 200" />
          <path d="M360 90 L360 150 L470 150 L470 200" />
          <path d="M560 90 L640 90 L640 150" />
        </g>
        <g fill="#F9FAFB" fillOpacity=".08">
          <rect x="200" y="60" width="60" height="30" />
          <rect x="600" y="40" width="80" height="30" />
        </g>
      </svg>
      <TrainingScene name={map}/>
      <div className="absolute inset-0 bg-black/45"/>
      <div className="absolute inset-0 bg-[radial-gradient(60%_80%_at_50%_50%,transparent,rgba(11,15,26,0.85))]" />
    </div>
  );
}

/* ---------- hero ---------- */
export function MatchHero({ m, me, hasMe = true }: { m: MatchView; me: string; hasMe?: boolean }) {
  const t = useT();
  const { mine, theirs } = sides(m, me);
  const won = mine.score > theirs.score;
  const leftTag = hasMe ? t("mp.you") : won ? t("mp.winner") : "";
  const rightTag = hasMe ? t("mp.opponent") : won ? "" : t("mp.winner");
  const [copied, setCopied] = useState(false);
  const duration = fmtDuration(m.durationSeconds, t);

  async function share() {
    const url = window.location.href;
    try {
      if (navigator.share) await navigator.share({ title: `${mapLabel(m.map)} ${mine.score}:${theirs.score} · DemoLens`, url });
      else {
        await navigator.clipboard.writeText(url);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }
    } catch { /* user cancelled */ }
  }

  return (
    <section aria-label={t("mp.result")} className="relative overflow-hidden rounded-3xl border border-line">
      <MapBackdrop map={m.map} />
      <div className="relative flex min-h-[220px] flex-col justify-between gap-6 p-5 md:p-7">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full bg-black/40 px-3 py-1 font-semibold uppercase tracking-wider backdrop-blur">{mapLabel(m.map)}</span>
          <span className="rounded-full bg-black/40 px-3 py-1 text-muted backdrop-blur">{t("mp.rounds", { n: m.roundsPlayed })} · {t("mp.source")}</span>
          <VerificationBadge v={m.verification} />
        </div>

        <div className="flex items-center justify-center gap-4 md:gap-8">
          <div className="min-w-0 flex-1 text-right">
            {leftTag ? <span className="mb-1 inline-block rounded bg-cyan/20 px-1.5 py-0.5 text-[10px] font-bold uppercase text-cyan">{leftTag}</span> : <span className="mb-1 block h-[18px]" />}
            <p className="truncate text-xl font-extrabold md:text-3xl">{prettyTeam(mine.name, t)}</p>
          </div>
          <div className="flex items-baseline gap-3 font-mono font-extrabold" aria-label={`${mine.score} to ${theirs.score}`}>
            <span className={`text-5xl md:text-7xl ${won ? "text-success drop-shadow-[0_0_24px_rgba(16,185,129,0.45)]" : hasMe ? "text-error" : "text-ink/80"}`}>{mine.score}</span>
            <span className="text-sm text-muted">{t("mp.vs")}</span>
            <span className={`text-5xl md:text-7xl ${!hasMe && !won ? "text-success drop-shadow-[0_0_24px_rgba(16,185,129,0.45)]" : "text-ink/80"}`}>{theirs.score}</span>
          </div>
          <div className="min-w-0 flex-1">
            {rightTag ? <span className="mb-1 inline-block rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-bold uppercase text-muted">{rightTag}</span> : <span className="mb-1 block h-[18px]" />}
            <p className="truncate text-xl font-extrabold md:text-3xl">{prettyTeam(theirs.name, t)}</p>
          </div>
        </div>

        <div className="flex items-center justify-between gap-3">
          <button onClick={share} className="inline-flex items-center gap-2 rounded-xl bg-black/50 px-4 py-2 text-sm font-semibold backdrop-blur hover:bg-black/70">
            {copied ? <Check size={16} className="text-success" /> : <Share2 size={16} />} {copied ? t("mp.copied") : t("mp.share")}
          </button>
          {hasMe ? (
            <span className={`rounded-full px-3 py-1 text-xs font-bold ${won ? "bg-success/20 text-success" : "bg-error/20 text-error"}`}>
              {won ? t("mp.victory") : t("mp.defeat")}
            </span>
          ) : <span />}
          {duration && (
            <span className="inline-flex items-center gap-1.5 rounded-xl bg-black/50 px-3 py-2 text-sm backdrop-blur">
              <Clock size={14} aria-hidden="true" /> {duration}
            </span>
          )}
        </div>
      </div>
    </section>
  );
}

/* ---------- action cards (rendering = Phase 4, shown honestly) ---------- */
const ACTIONS: { icon: typeof Film; title: Key; text: Key; accent?: boolean }[] = [
  { icon: Film, title: "mp.a1t", text: "mp.a1x", accent: true },
  { icon: Target, title: "mp.a2t", text: "mp.a2x" },
  { icon: Scissors, title: "mp.a3t", text: "mp.a3x" },
];

export function ActionCards({ m, me }: { m: MatchView; me: string }) {
  const t = useT();
  const { enabled, linkedSteamId } = useClips();
  const myMoments = useMemo(() => (me ? bestMoments(m, me, t).filter((x) => x.isMine) : []), [m, me, t]);
  const myRounds = m.rounds.filter((r) => r.t_players.includes(me) || r.ct_players.includes(me)).map((r) => r.number);
  const [round, setRound] = useState<number>(myRounds[0] ?? 1);
  const canRecord = enabled && !!me && myRounds.length > 0;
  return (
    <section aria-label={t("mp.tools")} className={`grid gap-3 ${(enabled || m.isSample) && myMoments.length ? "md:grid-cols-2" : "md:grid-cols-3"}`}>
      {ACTIONS.map(({ icon: Icon, title, text, accent }) => title === "mp.a3t" && (enabled || m.isSample) && myMoments.length > 0 ? (
        <MontageCard key={`${m.id}:${me}`} moments={myMoments} me={me} matchId={m.isSample ? undefined : m.id} />
      ) : title === "mp.a3t" && enabled && linkedSteamId ? (
        <article key={title} id="studio" className="flex flex-col items-start gap-3 rounded-2xl border border-cyan/30 bg-surface p-4">
          <h3 className="font-semibold">{t("mont.studio")}</h3>
          <CrossMatchButton />
        </article>
      ) : title === "mp.a2t" && canRecord ? (
        <div key={title} className="flex flex-col gap-3 rounded-2xl border border-primary/50 bg-gradient-to-r from-deep/40 to-surface p-4">
          <div className="flex items-center gap-4">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-primary/20 text-primary ring-1 ring-primary/40">
              <Icon size={20} aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="font-semibold">{t(title)}</p>
              <p className="text-sm text-muted">{t("clip.note")}</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor="clip-round">{t("clip.pick")}</label>
            <select id="clip-round" value={round} onChange={(e) => setRound(Number(e.target.value))}
              className="rounded-lg border border-line bg-elevated px-2 py-1.5 text-sm">
              {myRounds.map((n) => <option key={n} value={n}>{t("clip.round")} {n}</option>)}
            </select>
            <ClipButton kind="round" round={round} steamid={me} />
          </div>
        </div>
      ) : (
        <div key={title} aria-disabled="true"
          className={`relative flex items-center gap-4 rounded-2xl border p-4 ${accent ? "border-primary/50 bg-gradient-to-r from-deep/40 to-surface" : "border-line bg-surface"}`}>
          <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-xl ring-1 ${accent ? "bg-primary/20 text-primary ring-primary/40" : "bg-elevated text-cyan ring-line"}`}>
            <Icon size={20} aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <p className="font-semibold">{t(title)}</p>
            <p className="text-sm text-muted">{t(text)}</p>
          </div>
          <span className="absolute right-3 top-3 rounded-full bg-warning/15 px-2 py-0.5 text-[10px] font-bold uppercase text-warning">{t("common.soon")}</span>
        </div>
      ))}
    </section>
  );
}

function CrossMatchButton() {
  const t = useT();
  const { linkedSteamId, openDialog } = useClips();
  if (!linkedSteamId) return null;
  return <button type="button" onClick={() => openDialog({ kind: "montage", round: 0, rounds: [], steamid: linkedSteamId, crossMatch: true })}
    className="inline-flex items-center gap-1.5 rounded-lg bg-elevated px-3 py-2 text-xs font-semibold ring-1 ring-line hover:ring-cyan">
    <Film size={14} aria-hidden="true" /> {t("mont.multi")}
  </button>;
}

/** Pick which of my moments go into one video; the render agent records them back to back. */
function MontageCard({ moments, me, matchId }: { moments: Moment[]; me: string; matchId?: string }) {
  const [previewRound, setPreviewRound] = useState<number | null>(null);
  // A direct link can resolve before the hydrated match header reaches its final height.
  useEffect(() => {
    if (window.location.hash !== "#studio") return;
    const frame = requestAnimationFrame(() => document.getElementById("studio")?.scrollIntoView());
    return () => cancelAnimationFrame(frame);
  }, [matchId]);
  const t = useT();
  const { openDialog } = useClips();
  const ranked = useMemo(() => strongestRounds(moments), [moments]);
  const byRound = useMemo(() => [...ranked].sort((a, b) => a.round - b.round), [ranked]);
  const best = () => ranked.slice(0, AUTO_MONTAGE_ROUNDS).map((moment) => moment.round);
  const [picked, setPicked] = useState<number[]>(best);
  const selected = byRound.filter((moment) => picked.includes(moment.round));
  const toggle = (round: number) => setPicked((previous) => previous.includes(round)
    ? previous.filter((value) => value !== round)
    : previous.length < MAX_MONTAGE_ROUNDS ? [...previous, round] : previous);
  const preview = byRound.find((moment) => moment.round === previewRound);
  const atLimit = selected.length >= MAX_MONTAGE_ROUNDS;
  const seconds = selected.reduce((sum, moment) => sum + moment.seconds + 5, 0);
  const rounds = selected.map((moment) => moment.round);
  return (
    <article id="studio" className="scroll-mt-32 sm:scroll-mt-24 overflow-hidden rounded-2xl border border-cyan/30 bg-gradient-to-br from-[#102631] via-surface to-surface md:col-span-2">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-cyan/15 p-4 sm:p-5">
        <div className="flex min-w-0 items-center gap-3">
          <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-cyan/15 text-cyan ring-1 ring-cyan/35">
            <Scissors size={20} aria-hidden="true" />
          </span>
          <div>
            <h3 className="text-lg font-bold">{t("mont.studio")}</h3>
            <p className="text-sm text-muted">{t("mont.pick")}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => setPicked(best())} className="inline-flex items-center gap-2 rounded-lg border border-cyan/40 bg-cyan/10 px-3 py-2 text-sm font-semibold text-cyan hover:bg-cyan/20">
            <Sparkles size={15} aria-hidden="true" /> {t("mont.auto")}
          </button>
          <button type="button" onClick={() => setPicked([])} disabled={!selected.length}
            className="rounded-lg px-3 py-2 text-sm text-muted hover:bg-elevated disabled:opacity-50">{t("mont.clear")}</button>
        </div>
      </div>
      <div className="grid max-h-72 grid-cols-[repeat(auto-fit,minmax(min(100%,9rem),1fr))] gap-2 overflow-y-auto p-4 sm:p-5" role="group" aria-label={t("mont.pick")}>
        {byRound.map((moment) => {
          const on = picked.includes(moment.round);
          return (
            <button key={moment.round} type="button" aria-pressed={on} disabled={!on && atLimit} onClick={() => toggle(moment.round)}
              className={`flex min-h-11 min-w-0 items-center gap-2 rounded-lg border p-2 text-left text-xs font-semibold transition-colors disabled:opacity-45 ${on ? "border-cyan/50 bg-cyan/10 text-ink" : "border-line bg-elevated text-muted hover:border-cyan/50"}`}>
              <span aria-hidden="true" className={`grid size-5 shrink-0 place-items-center rounded border ${on ? "border-cyan bg-cyan text-black" : "border-muted/60"}`}>
                {on && <Check size={13} />}
              </span>
              <span className="font-mono">R{moment.round}</span>
              <span className="truncate">{MOMENT_LABEL[moment.primary]}</span>
            </button>
          );
        })}
      </div>
      {matchId && (
        <div className="space-y-3 px-4 pb-4 sm:px-5">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex flex-wrap items-center gap-2 text-sm">
              {t("studio.inspect")}
              <select value={previewRound ?? ""} className="rounded-lg border border-line bg-surface px-3 py-2"
                onChange={(event) => setPreviewRound(Number(event.target.value) || null)}>
                <option value="">{t("studio.choose")}</option>
                {byRound.map((moment) => <option value={moment.round} key={moment.round}>R{moment.round} · {MOMENT_LABEL[moment.primary] ?? moment.primary}</option>)}
              </select>
            </label>
            {preview && <button type="button" className="px-2 py-1 text-sm text-cyan" onClick={() => setPreviewRound(null)}>{t("clip.close")}</button>}
          </div>
          {preview && <Replay2D key={preview.round} matchId={matchId} rounds={[preview.round]} me={me}
            previewTick={Math.min(...preview.highlights.map((h) => h.evidence_ticks[0] ?? h.start_tick))} />}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line bg-surface/70 px-4 py-3 sm:px-5">
        <div role="status">
          <p className="text-sm font-semibold">{t("mont.selected", { n: rounds.length, s: seconds })}</p>
          <p className="text-xs text-muted">{t(atLimit ? "mont.limit" : "mont.order", { n: MAX_MONTAGE_ROUNDS })}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={!rounds.length} onClick={() => openDialog({
            kind: "montage", round: 0, rounds, steamid: me,
            initialOptions: { template: "hype", format: "9:16", beat: true, hud: false, broadcast_hud: true },
          })} className="inline-flex items-center gap-1.5 rounded-lg border border-fuchsia-400/50 bg-fuchsia-950/55 px-3 py-1.5 text-xs font-bold text-fuchsia-200 hover:bg-fuchsia-900/65 disabled:opacity-50">
            <Zap size={14} aria-hidden="true" /> {t("studio.shortForm")}
          </button>
          <MontageButton rounds={rounds} steamid={me} makeLabel="mont.review" />
          {matchId && <CrossMatchButton />}
        </div>
      </div>
    </article>
  );
}

/* ---------- moment card ---------- */
const MOMENT_STYLE: Record<string, { grad: string; badge: string; Icon: typeof Flame }> = {
  ace: { grad: "from-[#7a5200] via-[#3b1c5c] to-surface", badge: "bg-warning text-black", Icon: Sparkles },
  "4k": { grad: "from-[#5b21b6] via-[#2a1d5c] to-surface", badge: "bg-primary text-white", Icon: Flame },
  clutch: { grad: "from-[#0e5566] via-[#1e2b4f] to-surface", badge: "bg-cyan text-black", Icon: Zap },
  "3k": { grad: "from-[#3b1c8c] via-[#1e2638] to-surface", badge: "bg-primary/80 text-white", Icon: Flame },
  multi_kill: { grad: "from-[#1e3a5f] via-[#1e2638] to-surface", badge: "bg-elevated text-ink", Icon: Crosshair },
  wallbang: { grad: "from-[#4a3a1e] via-[#1e2638] to-surface", badge: "bg-elevated text-warning", Icon: Crosshair },
  noscope: { grad: "from-[#3a1e4a] via-[#1e2638] to-surface", badge: "bg-elevated text-primary", Icon: Crosshair },
};

export function MomentCard({ mo, rank }: { mo: Moment; rank: number }) {
  const t = useT();
  const st = MOMENT_STYLE[mo.primary] ?? MOMENT_STYLE.multi_kill;
  const { find, play } = useClips();
  const clip = find("moment", mo.round, mo.player);
  const video = clip?.status === "ready" && clip.url ? clip : null;
  const big = mo.primary === "clutch" ? mo.tags.find((t) => /^1v\d$/.test(t)) ?? "CLUTCH" : MOMENT_LABEL[mo.primary];
  return (
    <article className={`group relative flex w-[290px] shrink-0 snap-start flex-col overflow-hidden rounded-2xl border bg-surface transition-colors hover:border-primary/70 ${mo.isMine ? "border-cyan/50" : "border-line"}`}>
      <div className={`relative flex ${video?.options.format === "1:1" ? "aspect-square" : "aspect-video"} flex-col bg-gradient-to-br ${st.grad} p-3`}>
        {video && (
          <>
            {/* The finished clip is the card's preview: first frame as poster, plays muted on hover. */}
            <video src={`${video.url}#t=0.6`} muted loop playsInline preload="metadata" aria-hidden="true"
              className={`absolute inset-0 h-full w-full ${video.options.format === "1:1" ? "bg-black object-contain" : "object-cover"}`}
              onMouseEnter={(e) => void e.currentTarget.play().catch(() => {})}
              onMouseLeave={(e) => { e.currentTarget.pause(); e.currentTarget.currentTime = 0.6; }} />
            <button type="button" onClick={() => play(video)} aria-label={t("clip.watch")}
              className="absolute inset-0 z-10 flex items-center justify-center bg-gradient-to-t from-black/70 via-transparent to-black/30">
              <span className="flex h-12 w-12 items-center justify-center rounded-full bg-black/55 ring-1 ring-white/30 transition-transform group-hover:scale-110">
                <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z" /></svg>
              </span>
            </button>
          </>
        )}
        {!video && <div className="absolute inset-0 bg-[radial-gradient(circle_at_75%_30%,rgba(255,255,255,0.12),transparent_55%)]" />}
        <div className="relative flex items-start justify-between">
          <span className={`rounded-md px-2 py-0.5 text-[11px] font-extrabold ${st.badge}`}>{MOMENT_LABEL[mo.primary]}</span>
          <span className="flex gap-1">
            {rank === 0 && <span className="rounded-md bg-black/50 px-2 py-0.5 text-[11px] font-bold text-warning">{t("mp.top")}</span>}
            <span className="rounded-md bg-black/50 px-2 py-0.5 font-mono text-[11px]">R{mo.round}</span>
          </span>
        </div>
        <p className={`relative mt-1 text-3xl font-black italic leading-none tracking-tight drop-shadow-[0_4px_16px_rgba(0,0,0,0.6)] ${video ? "invisible" : ""}`}>{big}</p>
        {/* kill feed */}
        <ul className={`relative mt-auto space-y-0.5 ${video ? "hidden" : ""}`} aria-label={t("mp.feed")}>
          {mo.kills.slice(0, mo.kills.length > 3 ? 2 : 3).map((k, i) => (
            <li key={i} className="flex items-center gap-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[10px] leading-tight backdrop-blur">
              <span className="font-mono text-muted">{k.at}</span>
              <span className="font-semibold text-cyan">{k.weapon}</span>
              {k.headshot && <span title={t("mp.hs")} className="text-warning">HS</span>}
              {k.wallbang && <span title={t("mp.wb")} className="text-warning">WB</span>}
              {k.noscope && <span title={t("mp.ns")} className="text-primary">NS</span>}
              <span className="truncate text-ink/90">→ {k.victim}</span>
            </li>
          ))}
          {mo.kills.length > 3 && (
            <li className="w-fit rounded bg-black/55 px-1.5 py-0.5 text-[10px] text-muted backdrop-blur">{t("mp.more", { n: mo.kills.length - 2 })}</li>
          )}
        </ul>
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3.5">
        <p className="font-semibold leading-snug">{mo.title}</p>
        <p className="text-sm text-muted">
          {mo.playerName}
          {mo.isMine && <span className="ml-2 rounded bg-cyan/20 px-1.5 py-0.5 text-[10px] font-bold text-cyan">{t("common.you")}</span>}
        </p>
        <div className="mt-auto flex flex-wrap items-center gap-1.5">
          {mo.tags.map((t) => (
            <span key={t} className="rounded-md bg-elevated px-2 py-0.5 text-[11px] font-semibold text-ink/90 ring-1 ring-line">{t}</span>
          ))}
          <span className="ml-auto font-mono text-[11px] text-muted">{t("mp.clip", { n: mo.seconds })}</span>
        </div>
        <ClipButton kind="moment" round={mo.round} steamid={mo.player} className="self-start" />
      </div>
    </article>
  );
}

export function BestMoments({ m, me }: { m: MatchView; me: string }) {
  const { t } = useI18n();
  const { enabled } = useClips();
  const all = useMemo(() => bestMoments(m, me, t), [m, me, t]);
  // Only the signed-in player's own moments; without a linked player there is nothing "mine", so show all.
  const list = me ? all.filter((x) => x.isMine) : all;
  const mineCount = all.filter((x) => x.isMine).length;

  return (
    <section aria-labelledby="moments">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id="moments" className="text-lg font-bold">{t("mp.moments")}</h2>
        {enabled && mineCount > 0 && <RecordAllButton steamid={me} rounds={[...new Set(all.filter((x) => x.isMine).map((x) => x.round))].sort((a, b) => a - b)} />}
      </div>
      <div className="-mx-1 flex snap-x gap-4 overflow-x-auto px-1 pb-3">
        <article aria-disabled={!(enabled && mineCount > 0)} className="relative flex w-[290px] shrink-0 snap-start flex-col overflow-hidden rounded-2xl border border-dashed border-primary/50 bg-gradient-to-br from-deep/30 to-surface">
          <div className="grid aspect-video place-items-center">
            <div className="text-center">
              <Clapperboard className="mx-auto mb-2 text-primary" size={34} aria-hidden="true" />
              <p className="text-sm font-semibold">{t("mp.compT")}</p>
            </div>
          </div>
          <div className="p-3.5">
            <p className="font-semibold">{t("mp.compH")}</p>
            <p className="text-sm text-muted">{t("mp.compX")}</p>
            {enabled && mineCount > 0 ? (
              <MontageButton className="mt-2" makeLabel="mont.all" steamid={me} allKills
                rounds={[...new Set(all.filter((x) => x.isMine).map((x) => x.round))].sort((a, b) => a - b)} />
            ) : (
              <span className="mt-2 inline-block rounded-full bg-warning/15 px-2 py-0.5 text-[10px] font-bold uppercase text-warning">{t("common.soon")}</span>
            )}
          </div>
        </article>
        {list.map((mo, i) => <MomentCard key={mo.key} mo={mo} rank={i} />)}
        {!list.length && <p className="self-center px-4 text-sm text-muted">{t("mp.noMine")}</p>}
      </div>
    </section>
  );
}
