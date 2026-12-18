"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import {
  Activity, ArrowUpRight, ChartNoAxesCombined, CheckCheck, Crosshair, Flame, Map as MapIcon, Shield, Star, Swords, Target, Trophy,
  type LucideIcon,
} from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { call, getAnalytics, getToken, listFaceitMatches, type Analytics, type SeriesPoint, type FaceitMatchDto } from "@/lib/api";
import { faceitStats } from "@/lib/faceit-stats";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";

type NumberFormat = ReturnType<typeof useRegionalFormats>["number"];
type AvailableAnalytics = Extract<Analytics, { available: true }>;
type View = Analytics | "loading" | "signin" | "error";

function metric(format: NumberFormat, value: number | null, digits: number, unit?: "%") {
  if (value === null || !Number.isFinite(value)) return "—";
  return unit ? format(value / 100, {
    style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits,
  }) : format(value, { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

function MetricCard({ label, value, icon: Icon, hint, change }: {
  label: string; value: string; icon: LucideIcon; hint?: ReactNode; change?: ReactNode;
}) {
  return (
    <div className="relative min-w-0 overflow-hidden rounded-[20px] bg-surface p-3.5 sm:p-4.5">
      <span aria-hidden="true" className="absolute top-0 h-[3px] w-9 rounded-b-full bg-primary" />
      <div className="flex flex-wrap items-center gap-2">
        <span className="grid size-8 shrink-0 place-items-center rounded-[10px] bg-primary/15 text-primary">
          <Icon size={16} aria-hidden="true" />
        </span>
        <p className="min-w-0 flex-1 text-xs font-semibold leading-snug text-muted">{label}</p>
        {change}
      </div>
      <p className={`mt-3 break-words font-extrabold leading-tight tracking-tight tabular-nums ${value.length > 9 ? "text-lg sm:text-xl" : "text-2xl sm:text-[28px]"} ${value === "—" ? "text-muted" : "text-ink"}`}>{value}</p>
      {hint != null && <p className="mt-1 text-xs font-medium text-muted">{hint}</p>}
    </div>
  );
}

function Delta({ now, previous, digits = 2 }: { now: number | null; previous: number | null | undefined; digits?: number }) {
  const { number } = useRegionalFormats();
  if (now == null || previous == null) return null;
  const difference = now - previous;
  if (!Number.isFinite(difference) || Number(difference.toFixed(digits)) === 0) return null;
  return (
    <span className={`rounded-md px-1.5 py-0.5 font-mono text-[11px] tabular-nums ${difference > 0 ? "bg-success/10 text-success" : "bg-error/10 text-error"}`}>
      <span aria-hidden="true">{difference > 0 ? "▲ " : "▼ "}</span>
      {number(difference, { minimumFractionDigits: digits, maximumFractionDigits: digits, signDisplay: "always" })}
    </span>
  );
}

function Trend({ series, field, label, digits = 2, unit }: {
  series: SeriesPoint[];
  field: "rating" | "adr" | "kd" | "hs_pct";
  label: string;
  digits?: number;
  unit?: "%";
}) {
  const t = useT();
  const { number } = useRegionalFormats();
  const points = series.flatMap((match, index) => {
    const value = match[field];
    return value !== null && Number.isFinite(value) ? [{ match, value, index }] : [];
  });
  const latest = points.at(-1);
  const lo = points.reduce((low, point) => Math.min(low, point.value), Infinity);
  const hi = points.reduce((high, point) => Math.max(high, point.value), -Infinity);
  const avg = points.length ? points.reduce((sum, point) => sum + point.value, 0) / points.length : 0;
  const x = (index: number) => series.length === 1 ? 240 : 16 + (index * 448) / (series.length - 1);
  const y = (value: number) => lo === hi ? 56 : 96 - ((value - lo) / (hi - lo)) * 80;
  const path = points.map((point, index) =>
    `${points[index - 1]?.index === point.index - 1 ? "L" : "M"} ${x(point.index)} ${y(point.value)}`,
  ).join(" ");
  return (
    <figure className="min-w-0 rounded-2xl border border-line bg-surface/70 p-4 sm:p-5">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="text-sm font-semibold">{label}</span>
        {latest && lo !== hi && (
          <span className="font-mono text-xs text-muted">
            {t("an.range", { lo: metric(number, lo, digits, unit), hi: metric(number, hi, digits, unit) })}
          </span>
        )}
      </figcaption>
      {latest ? (
        <>
          <svg viewBox="0 0 480 112" className="my-3 w-full rounded-xl bg-bg/65" role="group" aria-label={label}>
            {points.length > 1 && <>
              <line x1="16" x2="464" y1={y(avg)} y2={y(avg)} stroke="currentColor" strokeDasharray="3 5" className="text-muted/65" />
              <path d={path} fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round"
                className="text-primary" />
            </>}
            {points.map(({ match, value, index }) => {
              const detail = [
                mapLabel(match.map), match.result ? t(`an.${match.result}`) : t("lb.unavailable"),
                metric(number, value, digits, unit), `${match.kills}/${match.deaths}/${match.assists}`,
              ].join(" · ");
              return (
                <Link key={match.match_id} href={`/matches/${match.match_id}`} aria-label={detail} className="group cursor-pointer" prefetch={false}>
                  <title>{detail}</title>
                  <circle cx={x(index)} cy={y(value)} r="12" fill="transparent" />
                  <circle cx={x(index)} cy={y(value)} r="4.5" stroke="var(--color-surface)" strokeWidth="1.5"
                    className={`group-hover:stroke-ink group-focus-visible:stroke-ink ${match.result === "win" ? "fill-success" : match.result === "loss" ? "fill-error" : "fill-muted"}`} />
                </Link>
              );
            })}
          </svg>
          <Link href={`/matches/${latest.match.match_id}`} className="inline-flex min-h-8 max-w-full items-center gap-1.5 text-xs text-muted hover:text-primary">
            <span className="truncate">{mapLabel(latest.match.map)}</span>
            <span className="font-mono font-semibold text-ink">{metric(number, latest.value, digits, unit)}</span>
            <ArrowUpRight size={13} className="shrink-0" aria-hidden="true" />
          </Link>
        </>
      ) : <p className="my-3 grid min-h-20 place-items-center rounded-xl bg-bg/65 text-xs text-muted">{t("lb.unavailable")}</p>}
    </figure>
  );
}

type Source = "demo" | "faceit";
type Rank = { level: number | null; elo: number | null };

function analyticsSource(selected: Source | null, linked: boolean, demo: View): Source {
  if (!linked) return "demo";
  return selected ?? (typeof demo !== "string" && !demo.available ? "faceit" : "demo");
}

function verifiedRank(status: Rank & { linked: boolean }): Rank {
  const { level, elo } = status;
  return {
    level: status.linked && level !== null && Number.isInteger(level) && level > 0 && level <= 10 ? level : null,
    elo: status.linked && elo !== null && Number.isSafeInteger(elo) && elo >= 0 ? elo : null,
  };
}

function RankPanel() {
  const { number } = useRegionalFormats();
  const t = useT();
  const [rank, setRank] = useState<Rank>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const token = getToken();
    if (!token) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && getToken() === token;
    call<Rank & { linked: boolean }>("/faceit/status", { signal: controller.signal, cache: "no-store" })
      .then((data) => { if (current()) setRank(verifiedRank(data)); })
      .catch(() => { if (current()) setFailed(true); });
    return () => controller.abort();
  }, [attempt]);
  return (
    <div className="flex items-center gap-3 rounded-[20px] bg-surface px-5 py-3 sm:min-w-48 sm:py-5">
      <span className="grid size-11 shrink-0 place-items-center rounded-full border-[3px] border-primary/75 bg-bg text-lg font-black tabular-nums">
        {rank?.level ?? "—"}
      </span>
      <div>
        <p className="text-[11px] font-bold tracking-wider text-muted">FACEIT</p>
        {failed ? <button type="button" className="text-sm font-semibold text-primary" onClick={() => {
          setFailed(false);
          setAttempt(n => n + 1);
        }}>{t("cb.retry")}</button> : (
          <p className="text-xl font-extrabold tabular-nums" aria-busy={!rank}>
            {rank?.elo != null ? number(rank.elo) : "—"} <span className="text-xs font-semibold text-primary">ELO</span>
          </p>
        )}
      </div>
    </div>
  );
}

function SectionLinks({ items }: { items: [string, string][] }) {
  const t = useT();
  return (
    <nav aria-label={t("pp.stats")} className="flex flex-wrap gap-1.5 border-b border-line pb-4">
      {items.map(([id, label]) => (
        <a key={id} href={`#${id}`} className="inline-flex min-h-9 items-center rounded-full bg-surface px-4 text-xs font-semibold transition hover:bg-primary/15 hover:text-primary focus-visible:text-primary">
          {label}
        </a>
      ))}
    </nav>
  );
}

/** Match the server's map win-rate denominator. A draw or missing result is not a loss. */
function seriesWinRate(series: SeriesPoint[]) {
  const decided = series.filter(m => m.result === "win" || m.result === "loss");
  return decided.length ? 100 * decided.filter(m => m.result === "win").length / decided.length : null;
}

function AccountBar({ source, change, summary }: {
  source: Source; change: (source: Source) => void; summary?: { matches: number; rate: number | null; formula?: string };
}) {
  const { profile } = useAccount();
  const t = useT();
  const { number } = useRegionalFormats();
  const name = profile?.faceit_nickname || profile?.username;
  return (
    <header className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="flex items-center gap-3 text-2xl font-extrabold tracking-tight sm:text-3xl">
          <Star size={23} className="text-primary" aria-hidden="true" />{t("pp.stats")}
        </h1>
        <Link href="/matches" className="inline-flex min-h-9 items-center gap-2 rounded-full bg-surface px-4 text-xs font-semibold hover:text-primary">
          {t("nav.matches")} <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </div>
      {name && <div className="flex flex-col gap-3 sm:flex-row">
        <div className="flex min-w-0 grow items-center gap-3 rounded-[20px] bg-surface p-4 sm:gap-4 sm:p-5">
          <span className="grid size-12 shrink-0 place-items-center rounded-full border border-primary/30 bg-gradient-to-br from-primary/30 to-elevated text-lg font-extrabold uppercase text-ink sm:size-14" aria-hidden="true">
            {Array.from(name).slice(0, 2).join("")}
          </span>
          <div className="min-w-0 grow">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
              <h2 className="min-w-0 truncate text-lg font-bold">{name}</h2>
              {profile?.faceit_id && <div role="group" aria-label={t("pp.stats")} className="inline-flex max-w-full flex-wrap rounded-full bg-bg/65 p-1">
                {(["demo", "faceit"] as const).map(id => <button type="button" key={id} aria-pressed={source === id}
                  onClick={() => change(id)}
                  className="flex min-h-8 items-center gap-1.5 rounded-full px-3 text-xs font-bold text-muted hover:text-ink aria-pressed:bg-elevated aria-pressed:text-ink aria-pressed:shadow-sm">
                  {id === "faceit" ? <><span className="text-primary" aria-hidden="true">◢</span> FACEIT</> : <><Activity size={13} aria-hidden="true" />{t("ml.analyzed")}</>}
                </button>)}
              </div>}
            </div>
            {summary && <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-xs font-medium text-muted">
              <span>{t("an.matches")} <strong className="ml-1 text-ink">{number(summary.matches)}</strong></span>
              <span>{t("an.winrate")} <strong className="ml-1 text-primary">{metric(number, summary.rate, 1, "%")}</strong></span>
              {summary.formula && <span>{t("an.formula", { f: summary.formula.replace(/^hltv_(\d+)_(\d+)$/i, "HLTV $1.$2") })}</span>}
            </div>}
          </div>
        </div>
        {profile?.faceit_id && <RankPanel key={profile.faceit_id} />}
      </div>}
    </header>
  );
}

function faceitSummary(data: FaceitMatchDto[], map: string) {
  const seen = new Set<string>();
  const rows = data.filter(row => {
    if ((map && row.map !== map) || seen.has(row.faceit_match_id)) return false;
    seen.add(row.faceit_match_id);
    return true;
  }).sort((a, b) => (b.finished_at ?? 0) - (a.finished_at ?? 0));
  const damage = rows.flatMap(r => r.adr !== null && Number.isFinite(r.adr) ? [r.adr] : []);
  return {
    rows,
    stats: faceitStats(rows),
    adr: damage.length ? damage.reduce((sum, value) => sum + value, 0) / damage.length : null,
    adrMatches: damage.length,
  };
}

function FaceitBoard({ history, summary, map, setMap }: {
  history: FaceitMatchDto[]; summary: ReturnType<typeof faceitSummary>; map: string; setMap: (map: string) => void;
}) {
  const t = useT();
  const { number, date } = useRegionalFormats();
  const { rows, stats, adr, adrMatches } = summary;
  const complete = rows.filter(row=>row.kills!=null && row.deaths!=null && row.assists!=null);
  const totals = faceitStats(complete);
  const maps = Array.from(new Set(history.map(m => m.map).filter(Boolean))).sort();
  return <>
    <SectionLinks items={[["overview", t("ad.overview")], ["recent", t("pp.recent")]]} />
    <section aria-labelledby="overview" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="overview" className="scroll-mt-24 text-xl font-bold">{t("ad.overview")}</h2>
        <select aria-label={t("ml.map")} value={map} onChange={event => setMap(event.target.value)}
          className="max-w-full rounded-full border border-line bg-surface px-4 py-2 text-sm">
          <option value="">{t("ml.allMaps")}</option>
          {maps.map(m => <option key={m} value={m}>{mapLabel(m)}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <MetricCard icon={Trophy} label={t("an.winrate")} value={metric(number, stats.rate, 1, "%")}
          hint={stats.results ? number(stats.wins) + " / " + number(stats.results) : null} />
        <MetricCard icon={Swords} label="K/D" value={metric(number, stats.kd, 2)} hint={t("ml.nGames", { n: number(stats.pairs) })} />
        <MetricCard icon={Crosshair} label={t("ml.colKda")} value={totals.kda.map(v => v === null ? "—" : number(v)).join(" / ")} hint={t("ml.nGames",{n:number(totals.matches)})} />
        <MetricCard icon={Target} label="ADR" value={metric(number, adr, 1)} hint={t("ml.nGames", { n: number(adrMatches) })} />
        <MetricCard icon={ChartNoAxesCombined} label={t("ml.analyzed")} value={number(rows.filter(m => m.match_id).length)} hint={t("ml.nGames", { n: number(stats.matches) })} />
      </div>
    </section>
    <section aria-labelledby="recent" className="space-y-3">
      <h2 id="recent" className="scroll-mt-24 text-xl font-bold">{t("pp.recent")}</h2>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        {rows.slice(0, 10).map(row => {
          const content = <>
            <div className="flex items-center justify-between gap-1 text-sm font-semibold">
              <span className="truncate">{row.map ? mapLabel(row.map) : "—"}</span>
              {row.match_id && <ArrowUpRight size={14} aria-hidden="true" />}
            </div>
            <p className={`my-2 text-xl font-extrabold tabular-nums ${row.won == null ? "text-muted" : row.won ? "text-success" : "text-error"}`}>
              {row.score?.map(v => number(v)).join(" – ") ?? "—"}
            </p>
            <p className="text-xs font-medium text-muted">{[row.kills, row.deaths, row.assists].map(v => v == null ? "—" : number(v)).join(" / ")}</p>
            {row.finished_at != null && <p className="mt-3 text-xs text-muted">{date(row.finished_at * 1000, { dateStyle: "medium" })}</p>}
          </>;
          const style = "min-w-0 rounded-[20px] bg-surface p-4";
          return row.match_id ? <Link key={row.faceit_match_id} href={`/matches/${row.match_id}`} prefetch={false}
            className={style + " hover:text-primary hover:ring-1 hover:ring-primary/60"}>{content}</Link>
            : <div key={row.faceit_match_id} className={style}>{content}</div>;
        })}
      </div>
    </section>
  </>;
}

export default function AnalyticsPage() {
  const { sessionEpoch } = useAccount();
  return <AnalyticsWorkspace key={sessionEpoch} />;
}

function AnalyticsWorkspace() {
  const t = useT();
  const { profile } = useAccount();
  const [selected, setSelected] = useState<Source | null>(null);
  const [map, setMap] = useState("");
  const [demo, setDemo] = useState<View>("loading");
  const [history, setHistory] = useState<FaceitMatchDto[] | "loading" | "signin" | "error">("loading");
  const source = analyticsSource(selected, !!profile?.faceit_id, demo);
  const external = source === "faceit";
  const view = external ? history : demo;
  const loading = view === "loading";
  useEffect(() => {
    if (!loading) return;
    const token = getToken();
    const failure = (reason: "signin" | "error") => external ? setHistory(reason) : setDemo(reason);
    if (!token) {
      failure("signin");
      return;
    }
    let active = true;
    const current = () => active && token === getToken();
    const failed = (error: { status?: number }) => {
      if (current()) failure(error.status === 401 ? "signin" : "error");
    };
    if (external) {
      listFaceitMatches().then(data => {
        if (current()) setHistory(data.error || !data.linked ? "error" : data.results);
      }).catch(failed);
    } else {
      getAnalytics().then(data => { if (current()) setDemo(data); }).catch(failed);
    }
    return () => { active = false; };
  }, [loading, external]);

  const analyzed = typeof view !== "string" && !Array.isArray(view) && view.available ? view : null;
  const faceit = Array.isArray(view) ? faceitSummary(view, map) : null;
  const summary = analyzed ? {
    matches: analyzed.career.matches, rate: seriesWinRate(analyzed.series), formula: analyzed.rating_formula,
  } : faceit?.stats;
  const message = loading ? "mp.loading" : view === "signin" ? "an.signin" : view === "error" ? "lb.unavailable" : external ? "ml.empty" : "an.empty";
  return (
    <div className="space-y-6">
      <AccountBar source={source} change={setSelected} summary={summary} />
      {analyzed ? <DemoAnalytics view={analyzed} /> : Array.isArray(view) && faceit?.rows.length ?
        <FaceitBoard history={view} summary={faceit} map={map} setMap={setMap} /> :
        <div className="card space-y-3 p-6 sm:p-8">
          <p className="text-sm text-muted" role={view === "error" ? "alert" : "status"}>{t(message)}</p>
          {view === "error" && <button type="button" className="rounded-lg border border-primary/50 px-3 py-2 text-sm font-medium hover:bg-primary/10"
            onClick={() => external ? setHistory("loading") : setDemo("loading")}>{t("cb.retry")}</button>}
          {view === "signin" && <Link href="/login?next=/analytics" className="inline-block text-sm font-semibold text-primary underline">{t("dash.signIn")}</Link>}
          {!external && typeof view !== "string" && <Link href="/matches" className="inline-flex items-center gap-2 rounded-xl bg-primary/20 px-3 py-2 text-sm font-semibold text-ink hover:bg-primary/30">
            {t("dash.upload")} <ArrowUpRight size={15} aria-hidden="true" />
          </Link>}
        </div>}
    </div>
  );
}

function DemoAnalytics({ view }: { view: AvailableAnalytics }) {
  const t = useT();
  const { number } = useRegionalFormats();

  const { career, form, series, maps } = view;
  const last = form.last5;
  const previous = form.previous5?.matches === last.matches ? form.previous5 : null;
  const recentMetrics: { label: string; icon: LucideIcon; value: number | null; previous?: number | null; digits: number; unit?: "%" }[] = [
    { label: t("an.rating"), icon: Star, value: last.rating, previous: previous?.rating, digits: 2 },
    { label: "K/D", icon: Swords, value: last.kd, previous: previous?.kd, digits: 2 },
    { label: "ADR", icon: Target, value: last.adr, previous: previous?.adr, digits: 1 },
    { label: "KAST", icon: CheckCheck, value: last.kast_pct, previous: previous?.kast_pct, digits: 1, unit: "%" },
    { label: "HS %", icon: Crosshair, value: last.hs_pct, previous: previous?.hs_pct, digits: 1, unit: "%" },
    { label: t("an.entry"), icon: Shield, value: last.entry_success_pct, previous: previous?.entry_success_pct, digits: 1, unit: "%" },
  ];
return (
    <>
      <SectionLinks items={[
        ["form", t("an.form")], ["career", t("an.career")],
        ["trend", t("an.trends")], ["maps", t("an.maps")],
      ]} />

      <section aria-labelledby="form" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="form" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.form")}</h2>
          {previous && <p className="text-xs text-muted">{t("an.formHelp")}</p>}
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {recentMetrics.map(({ label, icon, value, previous: prior, digits, unit }) => (
            <MetricCard key={label} label={label} icon={icon}
              value={metric(number, value, digits, unit)}
              hint={t("ml.nGames", { n: number(last.matches) })}
              change={<Delta now={value} previous={prior} digits={digits} />} />
          ))}
        </div>
      </section>

      <section aria-labelledby="career" className="space-y-3">
        <h2 id="career" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.career")}</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <MetricCard icon={Swords} label={t("an.entry")} value={metric(number, career.entry_success_pct, 1, "%")} />
          <MetricCard icon={Trophy} label={t("an.clutch")} value={`${number(career.clutch_wins)}/${number(career.clutch_attempts)}`} />
          <MetricCard icon={Flame} label={t("an.util")} value={metric(number, career.utility_damage_per_round, 1)} />
          <MetricCard icon={Crosshair} label="HS %" value={metric(number, career.hs_pct, 1, "%")} />
        </div>
      </section>

      <section aria-labelledby="trend" className="space-y-3">
        <h2 id="trend" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.trends")}</h2>
        <div className="grid gap-3 lg:grid-cols-2">
          <Trend series={series} field="rating" label={t("an.rating")} />
          <Trend series={series} field="adr" label="ADR" digits={1} />
          <Trend series={series} field="kd" label="K/D" />
          <Trend series={series} field="hs_pct" label="HS %" digits={1} unit="%" />
        </div>
        {series.length > 0 && <p className="text-xs text-muted">{t("an.legend")}</p>}
      </section>

      <section aria-labelledby="maps" className="space-y-3">
        <h2 id="maps" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.maps")}</h2>
        {maps.length ? (
          <>
            <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {maps.map((m) => (
                <li key={m.map} className="min-w-0 rounded-2xl border border-line bg-surface/80 p-4 sm:p-5">
                  <div className="flex items-center gap-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-primary/15 text-primary">
                      <MapIcon size={18} aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <h3 className="break-words text-sm font-semibold">{mapLabel(m.map) || "—"}</h3>
                      <p className="text-xs text-muted">{t("an.lead", { n: number(m.matches) })}</p>
                    </div>
                  </div>
                  <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4">
                    {[
                      { label: t("an.winrate"), value: metric(number, m.win_rate, 1, "%") },
                      { label: t("an.rating"), value: metric(number, m.rating, 2) },
                      { label: "K/D", value: metric(number, m.kd, 2) },
                      { label: "ADR", value: metric(number, m.adr, 1) },
                    ].map(({ label, value }) => (
                      <div key={label}>
                        <dt className="text-xs text-muted">{label}</dt>
                        <dd className="mt-0.5 font-mono text-sm font-semibold tabular-nums">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </li>
              ))}
            </ul>
            <p className="text-xs text-muted">{t("an.small")}</p>
          </>
        ) : <p className="card p-4 text-sm text-muted">{t("lb.unavailable")}</p>}
      </section>
    </>
  );
}
