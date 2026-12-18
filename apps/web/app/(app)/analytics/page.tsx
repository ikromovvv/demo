"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import {
  Activity, ArrowDown, ArrowUpRight, ChartNoAxesCombined, Crosshair, Flame, History, Map, Shield, Swords, Target, Trophy,
  type LucideIcon,
} from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { getAnalytics, getToken, listFaceitMatches, type Analytics, type SeriesPoint, type FaceitMatchDto } from "@/lib/api";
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

function MetricCard({ label, value, icon: Icon, hint }: { label: string; value: string; icon: LucideIcon; hint?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col rounded-2xl border border-line bg-surface/80 p-3.5 sm:p-5">
      <span className="mb-3 grid size-8 place-items-center rounded-lg bg-primary/12 text-[#b7a4ff] ring-1 ring-primary/20">
        <Icon size={17} aria-hidden="true" />
      </span>
      <p className="text-xs font-medium leading-snug text-muted sm:text-sm">{label}</p>
      <div className="mt-1.5 flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <p className={`break-words font-mono font-semibold leading-none tabular-nums ${value.length > 9 ? "text-sm sm:text-lg" : "text-xl sm:text-2xl"}`}>{value}</p>
        {hint && <span className="text-xs text-muted">{hint}</span>}
      </div>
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
                className="text-[#a689ff] drop-shadow-[0_0_4px_#855cff70]" />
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
                  <circle cx={x(index)} cy={y(value)} r="4.5" stroke="#101421" strokeWidth="1.5"
                    className={`group-hover:stroke-ink group-focus-visible:stroke-ink ${match.result === "win" ? "fill-success" : match.result === "loss" ? "fill-error" : "fill-muted"}`} />
                </Link>
              );
            })}
          </svg>
          <Link href={`/matches/${latest.match.match_id}`} className="inline-flex min-h-8 max-w-full items-center gap-1.5 text-xs text-muted hover:text-cyan">
            <span className="truncate">{mapLabel(latest.match.map)}</span>
            <span className="font-mono font-semibold text-ink">{metric(number, latest.value, digits, unit)}</span>
            <ArrowUpRight size={13} className="shrink-0" aria-hidden="true" />
          </Link>
        </>
      ) : <p className="my-3 grid min-h-20 place-items-center rounded-xl bg-bg/65 text-xs text-muted">{t("lb.unavailable")}</p>}
    </figure>
  );
}

function AnalyticsHeader({ name, career, formula }: { name: string; career?: AvailableAnalytics["career"]; formula?: string }) {
  const t = useT();
  const { number } = useRegionalFormats();
  return (
    <header className="relative isolate overflow-hidden rounded-3xl border border-[#524080] bg-[#14152a] px-5 py-6 sm:p-8">
      <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_right,#244d5d66,transparent_44%),radial-gradient(ellipse_at_top_left,#5840a87d,transparent_75%)]" />
      <div className="flex flex-wrap items-start justify-between gap-5">
        <div className="flex min-w-0 items-center gap-4">
          <span aria-hidden="true" className="grid size-12 shrink-0 place-items-center rounded-2xl border border-primary/50 bg-primary/20 text-xl font-bold uppercase text-[#decfff] sm:size-16">
            {name ? Array.from(name).slice(0, 2).join("") : <ChartNoAxesCombined size={25} />}
          </span>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">{t("plan.analytics.t")}</h1>
            {name && <p className="mt-1 break-all text-sm font-medium text-[#ded2fb]">{name}</p>}
          </div>
        </div>
        {career && <Link href="/matches" className="inline-flex min-h-10 items-center gap-2 rounded-xl border border-cyan/30 bg-cyan/8 px-3 text-sm font-semibold text-cyan hover:bg-cyan/15">
          {t("nav.matches")} <ArrowUpRight size={15} aria-hidden="true" />
        </Link>}
      </div>
      {career && (
        <div className="mt-6 flex flex-wrap items-baseline gap-x-3 gap-y-1 border-t border-white/10 pt-4 text-sm">
          <span className="font-medium text-ink">{t("an.lead", { n: number(career.matches) })}</span>
          {formula && <span className="text-xs text-muted">{t("an.formula", { f: formula })}</span>}
        </div>
      )}
    </header>
  );
}

function FaceitBoard() {
  const t = useT();
  const { number } = useRegionalFormats();
  const [data, setData] = useState<FaceitMatchDto[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [map, setMap] = useState("");
  useEffect(() => {
    const token = getToken();
    let active = true;
    listFaceitMatches().then((history) => {
      if (!active || token !== getToken()) return;
      if (history.error || !history.linked) setFailed(true);
      else setData(history.results);
    }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  if (failed || !data?.length) return <p className="card p-5" role="status">{t(failed ? "lb.unavailable" : data ? "ml.empty" : "mp.loading")}</p>;
  const maps = Array.from(new Set(data.map((m) => m.map).filter(Boolean))).sort();
  const rows = data.filter((m) => !map || m.map === map).sort((a,b) => (b.finished_at ?? 0) - (a.finished_at ?? 0));
  const stats = faceitStats(rows);
  return <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-lg font-bold">FACEIT · {t("ml.nGames", { n: stats.matches })}</h2>
      <select aria-label={t("ml.map")} value={map} onChange={(event) => setMap(event.target.value)}
        className="rounded-xl border border-line bg-surface px-3 py-2 text-sm">
        <option value="">{t("ml.allMaps")}</option>
        {maps.map((m) => <option key={m} value={m}>{mapLabel(m)}</option>)}
      </select>
    </div>
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <MetricCard icon={Trophy} label={t("an.winrate")} value={metric(number, stats.rate, 1, "%")} hint={stats.results ? stats.wins + "/" + stats.results : null} />
      <MetricCard icon={Swords} label="K/D" value={metric(number, stats.kd, 2)} hint={t("ml.nGames", {n: stats.pairs})} />
      <MetricCard icon={Crosshair} label={t("ml.colKda")} value={stats.kda.map(v => v ?? "—").join("/")} />
      <MetricCard icon={ChartNoAxesCombined} label={t("ml.analyzed")} value={String(rows.filter(m => m.match_id).length)} />
    </div>
    <section className="card p-5">
      <h2 className="mb-4 font-bold">{t("an.form")}</h2>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
        {rows.slice(0, 10).map((row) => {
          const content = <>
            <div className="flex items-center justify-between gap-1 text-sm font-semibold">{row.map ? mapLabel(row.map) : "—"}{row.match_id && <ArrowUpRight size={14} />}</div>
            <p className={`my-2 text-lg font-bold tabular-nums ${row.won == null ? "text-muted" : row.won ? "text-success" : "text-error"}`}>{row.score?.join(" – ") ?? "—"}</p>
            <p className="text-xs text-muted">{[row.kills, row.deaths, row.assists].map(v => v ?? "—").join(" / ")}</p>
          </>;
          const style = "rounded-xl border border-line bg-bg/60 p-3";
          return row.match_id ? <Link key={row.faceit_match_id} href={`/matches/${row.match_id}`} className={style + " hover:border-cyan"}>{content}</Link>
            : <div key={row.faceit_match_id} className={style}>{content}</div>;
        })}
      </div>
    </section>
  </div>;
}

export default function AnalyticsPage() {
  const { profile, sessionEpoch } = useAccount();
  const [source, setSource] = useState<number | null>(null);
  const t = useT();
  const faceit = !!profile?.faceit_id && source === sessionEpoch;
  return <>
    {profile?.faceit_id && <div className="mb-5 inline-flex gap-1 rounded-xl border border-line bg-surface p-1">
      {([false, true] as const).map((external) => <button key={String(external)} aria-pressed={faceit === external}
        onClick={() => setSource(external ? sessionEpoch : null)}
        className="rounded-lg px-4 py-2 text-sm font-bold text-muted aria-pressed:bg-primary/20 aria-pressed:text-ink">
        {external ? "FACEIT" : t("ml.analyzed")}
      </button>)}
    </div>}
    {faceit ? <div className="space-y-6"><AnalyticsHeader name={profile?.faceit_nickname || profile?.username || ""} /><FaceitBoard key={sessionEpoch} /></div>
      : <DemoAnalytics />}
  </>;
}

function DemoAnalytics() {
  const t = useT();
  const { profile, sessionEpoch } = useAccount();
  const { number } = useRegionalFormats();
  const [result, setResult] = useState<{ session: number; view: View }>({ session: sessionEpoch, view: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const token = getToken();
    if (!token) {
      setResult({ session: sessionEpoch, view: "signin" });
      return;
    }
    let active = true;
    const received = (view: View) => {
      if (active && token === getToken()) setResult({ session: sessionEpoch, view });
    };
    getAnalytics().then(received).catch((error: { status?: number }) => received(error?.status === 401 ? "signin" : "error"));
    return () => { active = false; };
  }, [attempt, sessionEpoch]);

  const view = result.session === sessionEpoch ? result.view : "loading";
  const name = profile?.faceit_nickname || profile?.username || "";
  if (typeof view === "string" || !view.available) {
    const message = view === "loading" ? "mp.loading" : view === "signin" ? "an.signin" : view === "error" ? "lb.unavailable" : "an.empty";
    return (
      <div className="space-y-5">
        <AnalyticsHeader name={name} />
        <div className="card space-y-3 p-6 sm:p-8">
          <p className="text-sm text-muted" role={view === "error" ? "alert" : "status"}>{t(message)}</p>
          {view === "error" && <button type="button" className="rounded-lg border border-primary/50 px-3 py-2 text-sm font-medium hover:bg-primary/10"
            onClick={() => { setResult({ session: sessionEpoch, view: "loading" }); setAttempt((value) => value + 1); }}>{t("cb.retry")}</button>}
          {view === "signin" && <Link href="/login" className="inline-block text-sm font-semibold text-cyan underline">{t("dash.signIn")}</Link>}
          {typeof view !== "string" && <Link href="/matches" className="inline-flex items-center gap-2 rounded-xl bg-primary/20 px-3 py-2 text-sm font-semibold text-ink hover:bg-primary/30">
            {t("dash.upload")} <ArrowUpRight size={15} aria-hidden="true" />
          </Link>}
        </div>
      </div>
    );
  }

  const { career, form, series, maps } = view;
  const last = form.last5;
  const previous = form.previous5?.matches === last.matches ? form.previous5 : null;
  const recentMetrics: { label: string; icon: LucideIcon; value: number | null; previous?: number | null; digits: number; unit?: "%" }[] = [
    { label: t("an.rating"), icon: Activity, value: last.rating, previous: previous?.rating, digits: 2 },
    { label: "K/D", icon: Swords, value: last.kd, previous: previous?.kd, digits: 2 },
    { label: "ADR", icon: Target, value: last.adr, previous: previous?.adr, digits: 1 },
    { label: "KAST", icon: Shield, value: last.kast_pct, previous: previous?.kast_pct, digits: 1, unit: "%" },
  ];
  const sections = [
    { id: "form", label: t("an.form"), icon: Activity },
    { id: "trend", label: t("an.trends"), icon: ChartNoAxesCombined },
    { id: "career", label: t("an.career"), icon: Trophy },
    { id: "maps", label: t("an.maps"), icon: Map },
  ];

  return (
    <div className="space-y-7 sm:space-y-9">
      <AnalyticsHeader name={name} career={career} formula={view.rating_formula} />

      <nav aria-label={t("plan.analytics.t")} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {sections.map(({ id, label, icon: Icon }) => (
          <a key={id} href={`#${id}`} className="flex min-h-11 items-center gap-2.5 rounded-xl border border-line bg-surface/80 px-3 py-2 text-xs font-medium text-ink hover:border-primary/65 hover:bg-primary/10 sm:text-sm">
            <Icon size={16} className="shrink-0 text-[#b7a4ff]" aria-hidden="true" />
            <span>{label}</span>
            <ArrowDown size={13} className="ml-auto shrink-0 text-muted" aria-hidden="true" />
          </a>
        ))}
      </nav>

      <section aria-labelledby="form" className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="form" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.form")}</h2>
          <p className="text-xs text-muted">
            {previous ? t("an.formHelp") : t("an.lead", { n: number(last.matches) })}
          </p>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {recentMetrics.map(({ label, icon, value, previous: prior, digits, unit }) => (
            <MetricCard key={label} label={label} icon={icon}
              value={metric(number, value, digits, unit)}
              hint={<Delta now={value} previous={prior} digits={digits} />} />
          ))}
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

      <section aria-labelledby="career" className="space-y-3">
        <h2 id="career" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.career")}</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <MetricCard icon={Swords} label={t("an.entry")} value={metric(number, career.entry_success_pct, 1, "%")} />
          <MetricCard icon={Trophy} label={t("an.clutch")} value={`${number(career.clutch_wins)}/${number(career.clutch_attempts)}`} />
          <MetricCard icon={Flame} label={t("an.util")} value={metric(number, career.utility_damage_per_round, 1)} />
          <MetricCard icon={Crosshair} label="HS %" value={metric(number, career.hs_pct, 1, "%")} />
        </div>
      </section>

      <section aria-labelledby="maps" className="space-y-3">
        <h2 id="maps" className="scroll-mt-24 text-xl font-semibold tracking-tight">{t("an.maps")}</h2>
        {maps.length ? (
          <>
            <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
              {maps.map((m) => (
                <li key={m.map} className="min-w-0 rounded-2xl border border-line bg-surface/80 p-4 sm:p-5">
                  <div className="flex items-center gap-3">
                    <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-cyan/10 text-cyan">
                      <Map size={18} aria-hidden="true" />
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
    </div>
  );
}
