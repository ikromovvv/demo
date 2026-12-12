"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getAnalytics, getToken, type Agg, type Analytics, type SeriesPoint } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";

const f = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : v.toFixed(d));

/** Metric trend: line over matches, one point per match; win/loss colours the dots (never colour alone: tooltip says it too). */
function Trend({ series, pick, label, digits = 2 }: { series: SeriesPoint[]; pick: (p: SeriesPoint) => number | null; label: string; digits?: number }) {
  const t = useT();
  const pts = series.map((p) => ({ v: pick(p), p })).filter((x): x is { v: number; p: SeriesPoint } => x.v !== null);
  if (pts.length < 2) return null;
  const W = 520, H = 120, P = 10;
  const lo = Math.min(...pts.map((x) => x.v)), hi = Math.max(...pts.map((x) => x.v));
  const span = hi - lo || 1;
  const x = (i: number) => P + (i * (W - 2 * P)) / (pts.length - 1);
  const y = (v: number) => H - P - ((v - lo) / span) * (H - 2 * P);
  const avg = pts.reduce((s, q) => s + q.v, 0) / pts.length;
  return (
    <figure className="card p-4">
      <figcaption className="mb-2 flex items-baseline justify-between text-sm">
        <span className="font-semibold">{label}</span>
        <span className="font-mono text-xs text-muted">{t("an.range", { lo: lo.toFixed(digits), hi: hi.toFixed(digits) })}</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${label}: ${pts.map((q) => q.v.toFixed(digits)).join(", ")}`}>
        <line x1={P} x2={W - P} y1={y(avg)} y2={y(avg)} stroke="currentColor" strokeDasharray="4 4" className="text-line" />
        <polyline fill="none" stroke="currentColor" strokeWidth="2" className="text-primary" points={pts.map((q, i) => `${x(i)},${y(q.v)}`).join(" ")} />
        {pts.map((q, i) => (
          <Link key={q.p.match_id} href={`/matches/${q.p.match_id}`}>
            <circle cx={x(i)} cy={y(q.v)} r="4.5" className={q.p.result === "win" ? "fill-success" : q.p.result === "loss" ? "fill-error" : "fill-muted"}>
              <title>{`${mapLabel(q.p.map)} · ${q.p.result ? t(`an.${q.p.result}` as never) : "?"} · ${q.v.toFixed(digits)} · ${q.p.kills}/${q.p.deaths}/${q.p.assists}`}</title>
            </circle>
          </Link>
        ))}
      </svg>
    </figure>
  );
}

function Delta({ now, prev, digits = 2 }: { now: number | null; prev: number | null | undefined; digits?: number }) {
  if (now === null || prev === null || prev === undefined) return null;
  const d = now - prev;
  if (Math.abs(d) < 0.005) return null;
  return <span className={`ml-2 text-xs ${d > 0 ? "text-success" : "text-error"}`}>{d > 0 ? "▲" : "▼"} {Math.abs(d).toFixed(digits)}</span>;
}

function Kpi({ label, value, hint }: { label: string; value: string; hint?: React.ReactNode }) {
  return (
    <div className="card p-4">
      <p className="font-mono text-2xl font-bold leading-none">{value}{hint}</p>
      <p className="mt-1.5 text-sm text-muted">{label}</p>
    </div>
  );
}

export default function AnalyticsPage() {
  const t = useT();
  const [data, setData] = useState<Analytics | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { if (getToken()) getAnalytics().then(setData).catch(() => setErr(true)); else setErr(true); }, []);
  if (err) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (!data) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  if (!data.available) return <p className="card p-6 text-muted">{t("an.empty")}</p>;
  const { career: c, form, series, maps } = data;
  const prev: Agg | null | undefined = form.previous5;
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("plan.analytics.t")}</h1>
        <p className="text-sm text-muted">{t("an.lead", { n: c.matches })} · {t("an.formula", { f: data.rating_formula })}</p>
      </header>

      <section aria-labelledby="form" className="space-y-3">
        <h2 id="form" className="text-lg font-bold">{t("an.form")}</h2>
        <p className="text-sm text-muted">{prev ? t("an.formHelp") : t("an.formNone")}</p>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label={t("an.rating")} value={f(form.last5.rating)} hint={<Delta now={form.last5.rating} prev={prev?.rating} />} />
          <Kpi label="K/D" value={f(form.last5.kd)} hint={<Delta now={form.last5.kd} prev={prev?.kd} />} />
          <Kpi label="ADR" value={f(form.last5.adr, 1)} hint={<Delta now={form.last5.adr} prev={prev?.adr} digits={1} />} />
          <Kpi label="KAST" value={c.kast_pct === null ? "—" : `${f(form.last5.kast_pct, 1)}%`} hint={<Delta now={form.last5.kast_pct} prev={prev?.kast_pct} digits={1} />} />
        </div>
      </section>

      <section aria-labelledby="trend" className="space-y-3">
        <h2 id="trend" className="text-lg font-bold">{t("an.trends")}</h2>
        <div className="grid gap-4 lg:grid-cols-2">
          <Trend series={series} pick={(p) => p.rating} label={t("an.rating")} />
          <Trend series={series} pick={(p) => p.adr} label="ADR" digits={1} />
          <Trend series={series} pick={(p) => p.kd} label="K/D" />
          <Trend series={series} pick={(p) => p.hs_pct} label="HS %" digits={1} />
        </div>
        <p className="text-xs text-muted">{t("an.legend")}</p>
      </section>

      <section aria-labelledby="career" className="space-y-3">
        <h2 id="career" className="text-lg font-bold">{t("an.career")}</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label={t("an.entry")} value={c.entry_success_pct === null ? "—" : `${f(c.entry_success_pct, 1)}%`} />
          <Kpi label={t("an.clutch")} value={`${c.clutch_wins}/${c.clutch_attempts}`} />
          <Kpi label={t("an.util")} value={f(c.utility_damage_per_round, 1)} />
          <Kpi label="HS %" value={c.hs_pct === null ? "—" : `${f(c.hs_pct, 1)}%`} />
        </div>
      </section>

      <section aria-labelledby="maps" className="space-y-3">
        <h2 id="maps" className="text-lg font-bold">{t("an.maps")}</h2>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-muted">
              <tr>{[t("an.map"), t("an.matches"), t("an.winrate"), t("an.rating"), "K/D", "ADR"].map((h) => <th key={h} scope="col" className="px-4 py-2.5 font-semibold">{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-line font-mono">
              {maps.map((m) => (
                <tr key={m.map}>
                  <th scope="row" className="px-4 py-2.5 text-left font-sans font-semibold">{mapLabel(m.map)}</th>
                  <td className="px-4 py-2.5">{m.matches}</td>
                  <td className="px-4 py-2.5">{m.win_rate === null ? "—" : `${m.win_rate}%`}</td>
                  <td className="px-4 py-2.5">{f(m.rating)}</td>
                  <td className="px-4 py-2.5">{f(m.kd)}</td>
                  <td className="px-4 py-2.5">{f(m.adr, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted">{t("an.small")}</p>
      </section>
    </div>
  );
}
