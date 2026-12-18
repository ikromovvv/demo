"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Play, Scissors } from "lucide-react";
import { getHighlightLibrary, getToken, setHighlightFeedback, type LibraryHighlight } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { ClipPlayer } from "@/components/clips";
import { WeaponKills } from "@/components/WeaponKills";

// Entry frags and round-winning kills happen every round; "all" shows the notable ones, the rest sit behind their own tab.
const ROUTINE = ["entry_frag", "round_winner"];
const ORDER = ["ace", "4k", "clutch", "3k", "multi_kill", "wallbang", "noscope", "entry_frag", "round_winner"];

export default function HighlightsPage() {
  const t = useT();
  const format = useRegionalFormats();
  const [rows, setRows] = useState<LibraryHighlight[] | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [type, setType] = useState("all");
  const [onlyClips, setOnlyClips] = useState(false);
  const [playing, setPlaying] = useState<LibraryHighlight | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    if (!getToken()) return setErr(true);
    const load = () => getHighlightLibrary().then((r) => { setRows(r.results); setCounts(r.counts); });
    load().catch(() => setErr(true));
    // A video recorded meanwhile appears by itself. Once a minute and only while the tab is seen: the API allows 600 requests an hour.
    const timer = window.setInterval(() => { if (!document.hidden) load().catch(() => {}); }, 60_000);
    return () => window.clearInterval(timer);
  }, []);
  const list = useMemo(() => (rows ?? []).filter((h) => (type === "all" ? !ROUTINE.includes(h.type) : h.type === type) && (!onlyClips || h.clip_id != null)), [rows, type, onlyClips]);
  if (err) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (!rows) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const types = ORDER.filter((k) => counts[k]);
  const notable = rows.filter((h) => !ROUTINE.includes(h.type)).length;
  const mark = (h: LibraryHighlight, fb: "correct" | "wrong") => {
    const next = h.feedback === fb ? "" : fb;
    setRows((rs) => rs!.map((x) => (x.id === h.id ? { ...x, feedback: next } : x)));
    setHighlightFeedback(h.id, next).catch(() => setRows((rs) => rs!.map((x) => (x.id === h.id ? h : x))));
  };
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t("nav.highlights")}</h1>
          <Link href="/montage" className="my-2 inline-flex items-center gap-2 rounded-lg bg-primary/15 px-3 py-2 text-sm font-semibold text-[#c9baff] hover:bg-primary/25">
            <Scissors size={16} /> {t("mont.studio")}
          </Link>
          <p className="text-sm text-muted">{t("hl.lead", { n: notable })}</p>
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" checked={onlyClips} onChange={(e) => setOnlyClips(e.target.checked)} className="h-4 w-4 accent-primary" /> {t("hl.onlyClips")}
        </label>
      </header>

      <WeaponKills onlyClips={onlyClips}>
      <div role="tablist" aria-label={t("hl.filter")} className="flex flex-wrap gap-2 text-sm">
        {["all", ...types].map((k) => (
          <button key={k} role="tab" aria-selected={type === k} onClick={() => setType(k)}
            className={`rounded-full border px-3 py-1 ${type === k ? "border-primary bg-primary font-semibold text-white" : "border-line text-muted hover:text-ink"}`}>
            {k === "all" ? t("hl.all", { n: notable }) : `${k.replace("_", " ").toUpperCase()} (${counts[k]})`}
          </button>
        ))}
      </div>

      {!rows.length && <p className="card p-6 text-muted">{t("hl.empty")}</p>}
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {list.map((h) => (
          <li key={h.id} className="card flex flex-col gap-2 p-4">
            <div className="flex items-start justify-between gap-2">
              <p className="font-semibold">{h.label}</p>
              <span className="rounded-md bg-elevated px-2 py-0.5 font-mono text-[11px] text-muted">R{h.round}</span>
            </div>
            <p className="text-sm text-muted">{mapLabel(h.map)} · {format.date(h.at, { dateStyle: "medium" })} · {t("hl.kills", { n: h.kills })}</p>
            <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
              {h.clip_id != null && (
                <button onClick={() => setPlaying(h)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white hover:bg-primary/85">
                  <Play size={14} aria-hidden="true" /> {t("clip.watch")}{h.clip_seconds ? ` · ${Math.round(h.clip_seconds)}s` : ""}
                </button>
              )}
              <Link href={`/matches/${h.match_id}`} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">{t("hl.open")}</Link>
              <span className="ml-auto flex gap-1" role="group" aria-label={t("hl.rate")}>
                {(["correct", "wrong"] as const).map((fb) => (
                  <button key={fb} onClick={() => mark(h, fb)} aria-pressed={h.feedback === fb} title={t(`hl.${fb}` as never)}
                    className={`rounded-md border px-2 py-1 text-xs ${h.feedback === fb ? (fb === "correct" ? "border-success text-success" : "border-error text-error") : "border-line text-muted hover:text-ink"}`}>
                    {fb === "correct" ? "👍" : "👎"}
                  </button>
                ))}
              </span>
            </div>
          </li>
        ))}
      </ul>

      </WeaponKills>

      {playing?.clip_id != null && <ClipPlayer key={playing.clip_id} matchId={String(playing.match_id)}
        clipId={playing.clip_id} title={playing.label} onClose={() => setPlaying(null)} />}
    </div>
  );
}
