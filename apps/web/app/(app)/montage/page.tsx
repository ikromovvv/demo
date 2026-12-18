"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Check, Clapperboard, Film, Layers3, Loader2, Play, Scissors, Sparkles } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { ClipsProvider, ClipVersions, useClips } from "@/components/clips";
import { getToken, getMatch, listMatches, type ClipOptions, type MatchListDto } from "@/lib/api";
import { clipCost, AUTO_MONTAGE_ROUNDS, DEFAULT_OPTIONS, MAX_MONTAGE_ROUNDS, strongestRounds, withTemplate } from "@/lib/clipOptions";
import { bestMoments, type Moment } from "@/lib/moments";
import { useI18n, useT } from "@/lib/i18n";
import { mapLabel } from "@/lib/data";
import { useRegionalFormats } from "@/lib/RegionalContext";

const styles = [
  ["pulse", "studio.pulse", "studio.pulseHint", "from-cyan/35 via-cyan/10"],
  ["cinema", "studio.cinema", "studio.cinemaHint", "from-orange-400/35 via-amber-800/15"],
  ["hype", "studio.hype", "studio.hypeHint", "from-fuchsia-400/40 via-pink-700/20"],
  ["square", "studio.square", "studio.squareHint", "from-emerald-400/40 via-emerald-800/20"],
  ["classic", "studio.classic", "studio.classicHint", "from-indigo-400/40 via-slate-600/20"],
] as const;

function Studio({ match }: { match: MatchListDto }) {
  const t = useT();
  const { lang } = useI18n();
  const label = (uz: string, ru: string, en: string) => lang === "uz" ? uz : lang === "ru" ? ru : en;
  const { clips, credits, openDialog, play, linkedSteamId } = useClips();
  const [style, setStyle] = useState<ClipOptions["template"]>("pulse");
  const [moments, setMoments] = useState<Moment[] | null>(null);
  const [picked, setPicked] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const own = match.mine!;
  const templateOptions = (template: ClipOptions["template"]) => ({
    ...withTemplate(DEFAULT_OPTIONS, template), beat: template === "pulse" || template === "hype",
  });
  const options = templateOptions(style);
  const estimate = clipCost("montage", options);
  const renders = clips.filter(c => c.steamid === own.steamid);
  const montages = renders.filter(c => c.kind === "montage");
  const ready = renders.filter(c => c.status === "ready" && c.url);
  const exactPreview = ready.filter(c => c.kind === "montage" && c.options.template === style).at(-1);
  const featured = exactPreview ?? ready.filter(c => c.kind === "montage").at(-1) ?? ready.at(-1);
  const job = montages.find(c => c.all_kills && c.options.template === style && ["queued", "rendering"].includes(c.status));
  const review = (multi: boolean) => openDialog({
    kind: "montage", round: 0, rounds: multi ? [] : [...picked].sort((a,b) => a-b), steamid: own.steamid, initialOptions: options,
    allKills: !multi && !picked.length, crossMatch: multi,
  });
  async function autoPick() {
    if (loading) return;
    const token = getToken();
    setLoading(true);
    setError(false);
    try {
      const ranked = moments ?? strongestRounds(bestMoments(await getMatch(String(match.id)), own.steamid, t).filter(m => m.isMine));
      if (token !== getToken()) return;
      setMoments(ranked);
      setPicked(ranked.slice(0, AUTO_MONTAGE_ROUNDS).map(m => m.round));
    } catch { setError(true); }
    finally { setLoading(false); }
  }
  return <div className="space-y-6">
    <div className="card-glow grid overflow-hidden lg:grid-cols-[1.1fr_1fr]">
      <div className="relative isolate grid min-h-52 place-items-center overflow-hidden bg-gradient-to-br from-[#222044] via-[#142941] to-bg">
        {featured?.poster && <img src={featured.poster} alt="" className="absolute inset-0 -z-20 h-full w-full object-cover" />}
        <div className="absolute inset-0 -z-10 bg-gradient-to-t from-black/90 via-black/20 to-black/30" />
        {featured ? <button onClick={() => play(featured)} aria-label={t("clip.watch")}
          className="grid size-16 place-items-center rounded-full bg-white text-bg shadow-xl transition hover:scale-105 hover:bg-cyan">
          <Play fill="currentColor" size={26} />
        </button> : <Film size={60} className="text-cyan/60" />}
        <div className="absolute inset-x-5 bottom-4 flex items-end justify-between gap-2 font-semibold">
          <span>{mapLabel(match.map_name)} · {t("ml.rounds", { n: match.rounds_played })}</span>
          {featured && <span className="text-xs text-cyan">
            {exactPreview ? label("Shablon namunasi", "Пример шаблона", "Template preview")
              : label("Oldingi video", "Предыдущий ролик", "Previous render")} · {featured.options.quality}
          </span>}
        </div>
      </div>
      <div className="space-y-4 p-5 sm:p-7">
        <p className="flex items-center gap-2 text-sm font-semibold text-cyan"><Sparkles size={17} /> {picked.length ? t("studio.roundCount", {n:picked.length}) : t("mont.all")}</p>
        <div className="flex flex-wrap items-center gap-4">
          <strong className="text-4xl font-bold tabular-nums">{own.kills} / {own.deaths} / {own.assists}</strong>
          <span className="text-xs text-muted">{t("ml.colKda")}</span>
        </div>
        <p className="font-mono text-xs text-muted">{t(styles.find(s => s[0] === style)![1])} · {options.quality} · {options.fps} FPS · {options.format}</p>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="rounded-lg bg-elevated px-3 py-1.5">{label("Taxminiy narx", "Оценка стоимости", "Estimated cost")} · {estimate}</span>
          {credits != null && <span className={estimate > credits ? "text-warning" : "text-muted"}>
            {label("Balans", "Баланс", "Balance")} · {credits}
          </span>}
          <span className={own.kills > 0 ? "text-success" : "text-warning"}>
            {own.kills > 0 ? label("Fraglar mavjud", "Есть фраги", "Eligible frags available")
              : label("Kamida 1 frag kerak", "Нужен хотя бы 1 фраг", "Requires at least 1 frag")}
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={loading || (!picked.length && (own.kills === 0 || !!job))} onClick={() => review(false)}
            className="btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-3 text-sm font-semibold disabled:opacity-60">
            {job && !picked.length ? <Loader2 size={16} className="animate-spin" /> : <Scissors size={16} />}
            {job && !picked.length ? t(job.status === "queued" ? "clip.queued" : "clip.rendering") : t("mont.review")}
          </button>
          <button disabled={loading} onClick={autoPick} className="rounded-xl bg-elevated px-4 py-3 text-sm font-medium hover:bg-line">{t(loading ? "mont.multiWorking" : "mont.auto")}</button>
        </div>
        {error && <p role="alert" className="text-sm text-error">{t("mont.multiLoadError")}</p>}
        {moments && (moments.length ? <div role="group" aria-label={t("mont.pick")} className="flex flex-wrap gap-2">
          {moments.map(m => <button key={m.round} title={m.title} aria-pressed={picked.includes(m.round)}
            disabled={picked.length >= MAX_MONTAGE_ROUNDS && !picked.includes(m.round)}
            onClick={() => setPicked(prev => prev.includes(m.round) ? prev.filter(r => r !== m.round) : [...prev,m.round])}
            className="rounded-lg border border-line px-3 py-2 text-xs aria-pressed:border-cyan aria-pressed:text-cyan disabled:opacity-40">R{m.round} · {m.title}</button>)}
          <button onClick={() => setPicked([])} className="text-xs text-muted hover:text-white">{t("mont.all")}</button>
        </div> : <p role="status" className="text-sm text-muted">{t("mont.multiNoRounds")}</p>)}
        {linkedSteamId === own.steamid && <button onClick={() => review(true)} className="flex items-center gap-2 text-sm font-semibold text-cyan hover:underline">
          <Layers3 size={16} /> {t("mont.multi")}
        </button>}
      </div>
    </div>
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" role="group" aria-label={t("mont.studio")}>
      {styles.map(([id, title, hint, colors]) => <button type="button" key={id} aria-pressed={id === style} onClick={() => setStyle(id)}
        className={`overflow-hidden rounded-2xl border bg-surface text-left transition hover:border-primary ${style === id ? "border-primary ring-1 ring-primary" : "border-line"}`}>
        <div className={`relative flex h-20 items-center justify-center gap-1 bg-gradient-to-tr ${colors} to-transparent`}>
          {id === "pulse" ? [12,25,17,41,25,52,21,33,18,22,11].map((h,i) => <span key={i} style={{height:h}} className="w-1.5 rounded-full bg-cyan/80" />)
            : <div className={`rounded border-2 border-white/65 bg-white/10 ${id === "square" ? "size-10" : id === "hype" ? "h-14 w-8" : id === "cinema" ? "h-8 w-20" : "h-10 w-16"}`} />}
          {id === style && <Check size={17} className="absolute right-3 top-3 text-white" />}
        </div>
        <div className="min-h-28 p-3">
          <strong className="text-sm">{t(title)}</strong>
          <p className="mt-1 text-xs leading-relaxed text-muted">{t(hint)}</p>
          <p className="mt-2 text-xs text-cyan">{templateOptions(id).format} · {clipCost("montage", templateOptions(id))} {label("kredit", "кр.", "credits")}</p>
        </div>
      </button>)}
    </div>
    <ClipVersions />
  </div>;
}

function Library() {
  const t = useT();
  const regional = useRegionalFormats();
  const [list, setList] = useState<MatchListDto[]>([]);
  const [selected, setSelected] = useState(0);
  const [page, setPage] = useState(1);
  const [more, setMore] = useState(false);
  const [state, setState] = useState<"busy" | "ok" | "failed" | "guest">("busy");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const token = getToken();
    if (!token) {
      setState("guest");
      return;
    }
    let active = true;
    setState("busy");
    listMatches(page).then(({results, next}) => {
      if (!active || token !== getToken()) return;
      const own = results.filter(m => m.mine?.steamid && ["ready","analyzed"].includes(m.demo.status));
      setList(previous => [...new Map([...previous, ...own].map(m => [m.id,m])).values()]);
      setMore(!!next);
      setState("ok");
    }).catch(error => {
      if (!active || token !== getToken()) return;
      if (error?.status === 401) {
        setList([]);
        setMore(false);
        setState("guest");
      } else setState("failed");
    });
    return () => { active = false; };
  }, [page, retry]);
  const match = list.find(m => m.id === selected) ?? list[0];
  return <div className="space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-4">
      <h1 className="flex items-center gap-3 text-2xl font-bold"><Clapperboard className="text-cyan" />{t("mont.studio")}</h1>
      {match && <select aria-label={t("mont.multiMatch")} value={match.id} onChange={e => setSelected(Number(e.target.value))}
        className="max-w-full rounded-xl border border-line bg-surface px-3 py-2 text-sm">
        {list.map(m => <option key={m.id} value={m.id}>{mapLabel(m.map_name)} · {regional.date(m.played_at ?? m.created_at, {dateStyle:"medium"})} · #{m.id}</option>)}
      </select>}
    </header>
    {state === "guest" && <Link href="/login?next=/montage" className="text-cyan underline">{t("dash.signIn")}</Link>}
    {state === "busy" && <p role="status">{t("mont.multiLoading")}</p>}
    {state === "failed" && <button onClick={() => setRetry(v => v + 1)}>{t("mont.multiLoadError")} · {t("ml.retry")}</button>}
    {more && state === "ok" && <button onClick={() => setPage(v => v + 1)} className="text-sm text-cyan">{t("mont.multiMore")}</button>}
    {match ? <ClipsProvider key={match.id} enabled matchId={String(match.id)}><Studio match={match} /></ClipsProvider>
      : state === "ok" && <div className="card p-6"><p>{t("mont.multiNone")}</p><Link href="/matches" className="text-cyan">{t("nav.matches")}</Link></div>}
  </div>;
}

export default function MontagePage() {
  const { sessionEpoch } = useAccount();
  return <Library key={sessionEpoch} />;
}
