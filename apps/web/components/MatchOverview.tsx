"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, ChartNoAxesCombined, CheckCheck, Clapperboard, Layers3, Play } from "lucide-react";
import { listClips, type Clip, type MatchListDto } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { ClipPlayer } from "./clips";

export type MatchFilter = "all" | "ready" | "clips";

function FeaturedClip({ match }: { match: MatchListDto }) {
  const t = useT();
  const [clip, setClip] = useState<Clip>();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    listClips(String(match.id), controller.signal).then((clips) => {
      if (controller.signal.aborted) return;
      const ready = clips.filter((item) => item.status === "ready" && item.url);
      setClip(ready.filter((item) => item.steamid === match.mine?.steamid).at(-1) ?? ready.at(-1));
    }).catch(() => {});
    return () => controller.abort();
  }, [match.id, match.mine?.steamid, match.clips]);
  if (!clip) return null;
  const title = [mapLabel(match.map_name), clip.player_name, clip.round_number ? t("tn.round", { n: clip.round_number }) : null]
    .filter(Boolean).join(" · ");
  return (
    <>
      <button onClick={() => setOpen(true)} aria-label={title}
        className="group relative isolate flex min-h-44 w-full items-end overflow-hidden rounded-2xl bg-elevated p-5 text-left ring-1 ring-line transition hover:ring-cyan/70 md:w-[43%]">
        {clip.poster && <img alt="" src={clip.poster} className="absolute inset-0 -z-20 h-full w-full object-cover transition-transform duration-500 motion-safe:group-hover:scale-105" />}
        <span className="absolute inset-0 -z-10 bg-gradient-to-r from-black/90 via-black/50 to-black/10" />
        <span className="absolute left-5 top-4 flex items-center gap-1.5 text-xs font-bold tracking-wider text-white">
          <Clapperboard size={14} className="text-cyan" /> {clip.kind === "montage" ? t("mont.title") : "POV"} · {clip.options.quality}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-2xl font-black tracking-tight text-white">{mapLabel(match.map_name)}</span>
          <span className="mt-1 block truncate text-sm text-white/85">{clip.player_name}
            {clip.round_number > 0 && <> · {t("tn.round", { n: clip.round_number })}</>}
          </span>
        </span>
        <span className="ml-3 flex flex-col items-center gap-2">
          <span className="grid size-12 place-items-center rounded-full bg-white text-bg shadow-lg transition-colors group-hover:bg-cyan"><Play size={22} fill="currentColor" /></span>
          {clip.duration_s != null && <span className="rounded-md bg-black/70 px-2 py-0.5 font-mono text-xs text-white">
            {Math.floor(Math.round(clip.duration_s) / 60)}:{String(Math.round(clip.duration_s) % 60).padStart(2, "0")}
          </span>}
        </span>
      </button>
      {open && <ClipPlayer initial={clip} matchId={String(match.id)} clipId={clip.id} title={title} onClose={() => setOpen(false)} />}
    </>
  );
}

export function MatchOverview({ matches, total, filter, change, name }: {
  matches: MatchListDto[]; total: number; filter: MatchFilter; change: (next: MatchFilter) => void; name: string;
}) {
  const t = useT();
  const videos = matches.filter((m) => m.clips > 0);
  const latest = videos.reduce<MatchListDto | undefined>((best, m) =>
    !best || Date.parse(m.played_at ?? m.created_at) > Date.parse(best.played_at ?? best.created_at) ? m : best, undefined);
  return (
    <div className="mb-5 flex flex-col gap-4 md:flex-row">
      <div className="card-glow min-w-0 flex-1 p-4 sm:p-5">
        <div className="mb-4 flex items-center justify-between gap-3">
          <strong className="truncate text-lg tracking-tight">{name || t("ml.yours")}</strong>
          <Link href="/analytics" className="inline-flex shrink-0 items-center gap-1.5 text-xs font-bold text-cyan hover:underline">
            <ChartNoAxesCombined size={15} /> {t("plan.analytics.t")} <ArrowUpRight size={14} />
          </Link>
        </div>
        <div className="grid grid-cols-3 gap-2" role="group" aria-label={t("ml.yours")}>
          {([
            ["all", t("ml.all"), total, Layers3],
            ["ready", t("ml.analyzed"), matches.length, CheckCheck],
            ["clips", t("ml.colClips"), videos.reduce((n,m)=>n+m.clips,0), Clapperboard],
          ] as const).map(([id, label, count, Icon]) => (
            <button key={id} aria-pressed={filter === id} onClick={() => change(id)}
              className={`rounded-xl px-2.5 py-3 text-left ring-1 transition sm:px-4 ${filter === id ? "bg-primary/15 ring-primary/70" : "bg-bg/45 ring-line hover:ring-primary/60"}`}>
              <span className="flex items-center justify-between gap-1 text-2xl font-bold tabular-nums">
                {count}<Icon size={17} className={id === "ready" ? "text-success" : id === "clips" ? "text-cyan" : "text-primary"} />
              </span>
              <span className="mt-1 block break-words text-xs font-medium text-muted">{label}</span>
            </button>
          ))}
        </div>
      </div>
      {latest && <FeaturedClip key={latest.id} match={latest} />}
    </div>
  );
}
