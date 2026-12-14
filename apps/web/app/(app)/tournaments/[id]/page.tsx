"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  cancelTournament, getTournament, joinTournament, leaveTournament, reportResult, startTournament, type TFixture, type TournamentDetail,
} from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function TournamentPage() {
  const { id } = useParams<{ id: string }>();
  const t = useT();
  const [d, setD] = useState<TournamentDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => { getTournament(id).then(setD).catch(() => setMissing(true)); }, [id]);
  useEffect(load, [load]);
  if (missing) return <p className="card p-6 text-muted">{t("tn.notFound")}</p>;
  if (!d) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const act = (p: Promise<TournamentDetail>) => { setErr(""); p.then(setD).catch((e: Error) => setErr(e.message)); };
  const last = d.rounds.length;
  const label = (n: number) => (n === last ? t("tn.final") : t("tn.round", { n }));

  const Player = ({ f, side }: { f: TFixture; side: "a" | "b" }) => {
    const p = f[side];
    const won = p && f.winner === p.id;
    return (
      <div className={`flex items-center justify-between gap-2 rounded px-2 py-1 text-sm ${won ? "bg-success/15 font-semibold" : ""}`}>
        <span className={p ? "" : "text-muted"}>{p ? p.name : f.bye ? t("tn.bye") : t("tn.tbd")}</span>
        {d.is_owner && d.status === "running" && p && f.a && f.b && !f.winner && (
          <button onClick={() => act(reportResult(d.id, f.id, p.id))} aria-label={`${t("tn.setWinner")}: ${p.name}`}
            className="rounded border border-line px-2 py-0.5 text-xs hover:border-primary">{t("tn.winner")}</button>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <Link href="/tournaments" className="text-sm text-muted hover:text-primary">← {t("tn.back")}</Link>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{d.name}</h1>
          <p className="text-sm text-muted">{t(`tn.st.${d.status}` as never)} · {t("tn.players", { n: d.players, max: d.max_players })} · {t("tn.by", { name: d.owner })}</p>
          {d.description && <p className="mt-2 text-sm">{d.description}</p>}
          {d.champion && <p className="mt-2 font-semibold text-success">{t("tn.champion", { name: d.champion })}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {d.status === "open" && !d.joined && <button onClick={() => act(joinTournament(d.id))} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white">{t("tn.join")}</button>}
          {d.status === "open" && d.joined && <button onClick={() => act(leaveTournament(d.id))} className="rounded-lg border border-line px-4 py-2 text-sm">{t("tn.leave")}</button>}
          {d.is_owner && d.status === "open" && (
            <button disabled={d.players < 4} onClick={() => act(startTournament(d.id))} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("tn.start")}</button>
          )}
          {d.is_owner && (d.status === "open" || d.status === "running") && (
            <button onClick={() => window.confirm(t("tn.confirmCancel")) && act(cancelTournament(d.id))} className="rounded-lg border border-line px-4 py-2 text-sm text-error">{t("tn.cancel")}</button>
          )}
        </div>
      </header>
      {d.is_owner && d.status === "open" && <p className="text-xs text-muted">{d.players < 4 ? t("tn.needFour") : t("tn.drawNote")}</p>}
      {err && <p role="alert" className="text-sm text-error">{err}</p>}

      {d.rounds.length > 0 ? (
        <section aria-labelledby="br" className="overflow-x-auto">
          <h2 id="br" className="sr-only">{t("tn.bracket")}</h2>
          <div className="flex min-w-max gap-6">
            {d.rounds.map((r) => (
              <div key={r.round} className="flex w-56 flex-col justify-around gap-3">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{label(r.round)}</h3>
                {r.fixtures.map((f) => (
                  <div key={f.id} className="card space-y-1 p-2"><Player f={f} side="a" /><Player f={f} side="b" /></div>
                ))}
              </div>
            ))}
          </div>
        </section>
      ) : (
        <section aria-labelledby="en" className="card p-5">
          <h2 id="en" className="font-semibold">{t("tn.entries")}</h2>
          <ul className="mt-2 divide-y divide-line text-sm">
            {d.entries.map((e) => <li key={e.id} className="py-2">{e.name}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
