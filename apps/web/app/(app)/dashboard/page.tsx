"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Upload } from "lucide-react";
import { getMatch, getMyStats, getToken, listMatches, type MyStats } from "@/lib/api";
import type { MatchView } from "@/lib/types";
import { LogoMark } from "@/components/Logo";
import {
  HighlightList, InsightList, MapArt, Radar, RoundTimeline, SampleNotice, StatCard, VerificationBadge,
} from "@/components/match";
import { fmt, insights, mapLabel, SAMPLE_ME, sampleMatch, teamScore } from "@/lib/data";
import { useT } from "@/lib/i18n";

interface Data { m: MatchView; stats: MyStats | null; sample: boolean }

/** The signed-in user's newest analyzed match and career stats; the bundled sample only when there is nothing real. */
function useDashboardData(): Data | null {
  const [data, setData] = useState<Data | null>(null);
  useEffect(() => {
    const sample = () => setData({ m: sampleMatch(), stats: null, sample: true });
    if (!getToken()) return sample();
    Promise.all([listMatches(), getMyStats().catch(() => null)])
      .then(async ([{ results }, stats]) => {
        if (!results.length) return sample();
        const newest = [...results].sort((a, b) => +new Date(b.played_at ?? b.created_at) - +new Date(a.played_at ?? a.created_at))[0];
        setData({ m: await getMatch(String(newest.id)), stats: stats?.available ? stats : null, sample: false });
      })
      .catch(sample);
  }, []);
  return data;
}

export default function Dashboard() {
  const data = useDashboardData();
  const t = useT();
  if (!data) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const { m, stats, sample } = data;
  const me = m.players.find((p) => (sample ? p.steamid === SAMPLE_ME : p.is_me)) ?? m.players[0];
  const score = teamScore(m, me.steamid);
  const names = Object.fromEntries(m.players.map((p) => [p.steamid, p.name]));
  const myHighlights = m.highlights.filter((h) => h.player === me.steamid && !["entry_frag", "round_winner"].includes(h.type));

  return (
    <>
      {sample && <SampleNotice />}

      {/* Welcome banner: C layout with D's glow identity */}
      <section className="card-glow relative overflow-hidden p-6 md:p-8">
        <div className="pointer-events-none absolute -right-10 -top-16 h-72 w-72 rounded-full bg-primary/25 blur-3xl" />
        <LogoMark size={190} className="pointer-events-none absolute -right-6 top-1/2 hidden -translate-y-1/2 rotate-[-8deg] opacity-80 drop-shadow-[0_20px_40px_rgba(109,40,217,0.6)] md:block" />
        <div className="relative max-w-xl">
          <h1 className="text-2xl font-bold md:text-3xl">{t("dash.welcome", { name: me.name })} <span aria-hidden="true">👋</span></h1>
          <p className="mt-2 text-muted">{t("dash.lead")}</p>
          <Link href="/matches" className="btn-primary mt-5 inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold text-white">
            <Upload size={16} /> {t("dash.upload")}
          </Link>
        </div>
      </section>

      <section aria-label={t("dash.keyStats")} className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard icon="trophy" tone="success" value={fmt(stats?.avg_rating ?? me.rating, 2)} label={t("dash.rating")} />
        <StatCard icon="crosshair" tone="primary" value={fmt(stats?.kd ?? me.kd, 2)} label={t("dash.kd")} />
        <StatCard icon="flame" tone="cyan" value={fmt(stats?.adr ?? me.adr, 1)} label="ADR" />
        <StatCard icon="layers" tone="warning" value={fmt(stats?.kast_pct ?? me.kast_pct, 0, "%")} label="KAST" />
      </section>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.6fr_1fr]">
        <section aria-labelledby="latest" className="card p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 id="latest" className="font-semibold">{t("dash.latest")}</h2>
            <VerificationBadge v={m.verification} />
          </div>
          <div className="grid gap-5 md:grid-cols-[1fr_1.1fr]">
            <div>
              <Link href={`/matches/${m.id}`} aria-label={t("dash.open", { map: mapLabel(m.map) })}>
                <MapArt map={m.map} className="aspect-video" />
              </Link>
              <div className="mt-3 flex items-center justify-between">
                <p className="font-mono text-lg font-bold">
                  <span className={score.won ? "text-success" : "text-error"}>{score.mine}</span>
                  <span className="text-muted"> : </span>
                  {score.theirs}
                  <span className={`ml-2 rounded px-1.5 py-0.5 font-sans text-[11px] font-bold ${score.won ? "bg-success/15 text-success" : "bg-error/15 text-error"}`}>
                    {score.won ? t("common.win") : t("common.loss")}
                  </span>
                </p>
                <p className="font-mono text-xs text-muted">{me.kills}/{me.deaths}/{me.assists} · HS {fmt(me.hs_pct, 0, "%")}</p>
              </div>
            </div>
            <div>
              <h3 className="mb-2 text-sm font-semibold">
                {t("dash.takeaways")} <span className="font-normal text-muted">{t("dash.ruleBased")}</span>
              </h3>
              <InsightList items={insights(me, m.players, t)} />
            </div>
          </div>
          <div className="mt-5 border-t border-line pt-4">
            <h3 className="mb-2 text-sm font-semibold">{t("dash.rounds")}</h3>
            <RoundTimeline match={m} me={me.steamid} />
          </div>
        </section>

        <section aria-labelledby="perf" className="card p-5">
          <h2 id="perf" className="mb-2 font-semibold">{t("dash.performance")}</h2>
          <Radar player={me} />
        </section>
      </div>

      <section aria-labelledby="hl" className="card mt-6 p-5">
        <div className="mb-2 flex items-center justify-between">
          <h2 id="hl" className="font-semibold">{t("dash.yourHl")}</h2>
          <Link href={`/matches/${m.id}`} className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
            {t("dash.full")} <ArrowRight size={14} />
          </Link>
        </div>
        <HighlightList items={myHighlights} names={names} tickrate={m.tickrate} />
      </section>
    </>
  );
}
