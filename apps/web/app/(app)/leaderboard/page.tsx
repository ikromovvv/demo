"use client";

import { useEffect, useState } from "react";
import { getLeaderboard, getToken, type Leaderboard } from "@/lib/api";
import { useT } from "@/lib/i18n";

const f = (v: number | null, d = 2) => (v === null ? "—" : v.toFixed(d));

export default function LeaderboardPage() {
  const t = useT();
  const [data, setData] = useState<Leaderboard | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => { if (getToken()) getLeaderboard().then(setData).catch(() => setErr(true)); else setErr(true); }, []);
  if (err) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (!data) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const me = data.me;
  const left = me ? me.excluded.unverified + me.excluded.risk + me.excluded.flagged : 0;
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("plan.leaderboard.t")}</h1>
        <p className="text-sm text-muted">{t("lb.rule", { n: data.min_matches })}</p>
      </header>

      {me && (
        <section aria-labelledby="mine" className="card-glow p-5">
          <h2 id="mine" className="font-semibold">{t("lb.you")}</h2>
          <p className="mt-1 text-sm text-muted">{t("lb.counted", { n: me.matches })}</p>
          {me.needs > 0 && <p className="mt-1 text-sm text-warning">{t("lb.needs", { n: me.needs })}</p>}
          {left > 0 && (
            <p className="mt-1 text-sm text-muted">
              {t("lb.left", { n: left })}
              {me.excluded.unverified > 0 && ` · ${t("lb.unverified", { n: me.excluded.unverified })}`}
              {me.excluded.risk > 0 && ` · ${t("lb.risk", { n: me.excluded.risk })}`}
              {me.excluded.flagged > 0 && ` · ${t("lb.flagged", { n: me.excluded.flagged })}`}
            </p>
          )}
          {!me.public && <p className="mt-1 text-sm text-muted">{t("lb.private")}</p>}
        </section>
      )}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase text-muted">
            <tr>{["#", t("lb.player"), t("an.matches"), t("an.rating"), "K/D", "ADR", "KAST"].map((h) => <th key={h} scope="col" className="px-4 py-2.5 font-semibold">{h}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line font-mono">
            {data.results.map((r) => (
              <tr key={r.user} className={r.me ? "bg-primary/10" : ""}>
                <td className="px-4 py-2.5">{r.rank}</td>
                <th scope="row" className="px-4 py-2.5 text-left font-sans font-semibold">{r.user}{r.me && <span className="ml-2 rounded bg-cyan/20 px-1.5 py-0.5 text-[10px] font-bold text-cyan">{t("common.you")}</span>}</th>
                <td className="px-4 py-2.5">{r.matches}</td>
                <td className="px-4 py-2.5">{f(r.rating)}</td>
                <td className="px-4 py-2.5">{f(r.kd)}</td>
                <td className="px-4 py-2.5">{f(r.adr, 1)}</td>
                <td className="px-4 py-2.5">{r.kast_pct === null ? "—" : `${f(r.kast_pct, 1)}%`}</td>
              </tr>
            ))}
            {!data.results.length && <tr><td colSpan={7} className="px-4 py-6 text-center font-sans text-muted">{t("lb.empty")}</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
