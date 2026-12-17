"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  cancelTournament, clearScoreReports, getTournament, joinTournament, leaveTournament, reportResult, reportScore, startTournament, undoResult, type TFixture, type TournamentDetail, type TStage,
} from "@/lib/api";
import { useAccount } from "@/components/AppShell";
import { TournamentTeamSelect } from "@/components/TournamentTeamSelect";
import { TournamentScore } from "@/components/TournamentScore";
import { useT } from "@/lib/i18n";

export default function TournamentPage() {
  const { id } = useParams<{ id: string }>();
  const { sessionEpoch } = useAccount();
  return <TournamentContent key={`${sessionEpoch}:${id}`} id={id} />;
}

function TournamentContent({ id }: { id: string }) {
  const t = useT();
  const [d, setD] = useState<TournamentDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [joiningTeam, setJoiningTeam] = useState(false);
  const [teamId, setTeamId] = useState<number>();
  const acting = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    getTournament(id, controller.signal).then((data) => {
      if (!controller.signal.aborted) {
        setD(data);
        setMissing(false);
      }
    }).catch((error: Error & { status?: number }) => {
      if (!controller.signal.aborted) {
        if (error.status === 404) setMissing(true);
        else setLoadFailed(true);
      }
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [id, attempt]);
  function refresh() {
    setErr("");
    setLoadFailed(false);
    setLoading(true);
    setAttempt((n) => n + 1);
  }
  if (missing) return <p className="card p-6 text-muted">{t("tn.notFound")}</p>;
  if (!d) return loading
    ? <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>
    : <p role="alert" className="card p-6">{t("tn.loadFailed")} <button onClick={refresh} className="min-h-11 px-2 text-primary">{t("tn.refresh")}</button></p>;
  async function act(action: () => Promise<TournamentDetail>) {
    if (acting.current || loading) return;
    acting.current = true;
    setBusy(true);
    setErr("");
    try {
      setD(await action());
      setJoiningTeam(false);
      setTeamId(undefined);
    } catch (error) {
      setErr(error instanceof Error ? error.message : t("tn.loadFailed"));
    } finally {
      acting.current = false;
      setBusy(false);
    }
  }
  const blocked = busy || loading;
  const teamMode = d.mode === "team";
  const need = d.format === "groups" ? 6 : 4;
  const heading = (s: TStage) => s.stage === "group" ? t("tn.group", { g: String.fromCharCode(64 + s.group) }) : s.stage === "main" ? t("tn.bracket") : t(`tn.s.${s.stage}`);
  const label = (s: TStage, n: number) => {
    if (s.stage === "final") return n === 1 ? t("tn.grandFinal") : t("tn.reset");
    return (s.stage === "main" || s.stage === "playoff") && n === s.rounds.length ? t("tn.final") : t("tn.round", { n });
  };

  const renderPlayer = ({ f, side }: { f: TFixture; side: "a" | "b" }) => {
    const p = f[side];
    const won = p && f.winner === p.id;
    return (
      <div className={`flex items-center justify-between gap-2 rounded px-2 py-1 text-sm ${won ? "bg-success/15 font-semibold" : ""}`}>
        <span className={`min-w-0 [overflow-wrap:anywhere] ${p ? "" : "text-muted"}`}>
          {p && f.score_status !== undefined && !f.bye && <span className="mr-1 font-mono text-xs text-muted">{side.toUpperCase()} ·</span>}
          {p ? p.name : f.bye ? t("tn.bye") : t("tn.tbd")}
        </span>
        {d.is_owner && d.status === "running" && p && f.a && f.b && !f.winner && !teamMode && f.score_status === undefined && (
          <button disabled={blocked} onClick={() => void act(() => reportResult(d.id, f.id, p.id))} aria-label={`${t("tn.setWinner")}: ${p.name}`}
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
          <p className="text-sm text-muted">{t(`tn.st.${d.status}` as never)} · {t(`tn.f.${d.format}`)} · {t(teamMode ? "tn.teams" : "tn.players", { n: d.players, max: d.max_players })} · {t("tn.by", { name: d.owner })}</p>
          {d.description && <p className="mt-2 text-sm">{d.description}</p>}
          {d.champion && <p className="mt-2 font-semibold text-success">{t("tn.champion", { name: d.champion })}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <button disabled={blocked} onClick={refresh} className="rounded-lg border border-line px-4 py-2 text-sm">{t(loading ? "mp.loading" : "tn.refresh")}</button>
          {d.status === "open" && !d.joined && <button disabled={blocked} aria-expanded={teamMode ? joiningTeam : undefined} onClick={() => teamMode ? setJoiningTeam((v) => !v) : void act(() => joinTournament(d.id))} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white">{t(teamMode ? "tn.joinTeam" : "tn.join")}</button>}
          {d.status === "open" && d.joined && <button disabled={blocked} onClick={() => void act(() => leaveTournament(d.id))} className="rounded-lg border border-line px-4 py-2 text-sm">{t("tn.leave")}</button>}
          {d.is_owner && d.status === "open" && (
            <button disabled={blocked || d.players < need} onClick={() => void act(() => startTournament(d.id))} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("tn.start")}</button>
          )}
          {d.is_owner && (d.status === "open" || d.status === "running") && (
            <button disabled={blocked} onClick={() => window.confirm(t("tn.confirmCancel")) && void act(() => cancelTournament(d.id))} className="rounded-lg border border-line px-4 py-2 text-sm text-error">{t("tn.cancel")}</button>
          )}
        </div>
      </header>
      {joiningTeam && !d.joined && d.status === "open" && teamMode && (
        <form className="card max-w-md space-y-3 p-4" onSubmit={(event) => {
          event.preventDefault();
          if (teamId !== undefined) void act(() => joinTournament(d.id, teamId));
        }}>
          <TournamentTeamSelect value={teamId} onChange={setTeamId} disabled={blocked} />
          <button disabled={blocked || teamId === undefined}
            className="min-h-11 rounded-lg bg-primary px-4 text-sm font-semibold text-white disabled:opacity-50">{t("tn.joinTeam")}</button>
        </form>
      )}
      {busy && <p role="status" className="text-xs text-muted">{t("tn.working")}</p>}
      {d.is_owner && d.status === "open" && <p className="text-xs text-muted">{d.players < need ? t(teamMode ? "tn.needTeams" : "tn.need", { n: need }) : t("tn.drawNote")}</p>}
      {(err || loadFailed) && <p role="alert" className="text-sm text-error">{err || t("tn.loadFailed")}</p>}

      {d.standings.length > 0 && (
        <section aria-label={t("tn.standings")} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {d.standings.map((g) => (
            <table key={g.group} className="card w-full p-3 text-sm">
              <caption className="pb-1 text-left text-xs font-semibold uppercase tracking-wide text-muted">{t("tn.group", { g: String.fromCharCode(64 + g.group) })}</caption>
              <thead className="sr-only"><tr><th>{t(teamMode ? "tn.team" : "tn.player")}</th><th>{t("tn.wins")}</th><th>{t("tn.losses")}</th></tr></thead>
              <tbody>
                {g.rows.map((r, i) => (
                  <tr key={r.id} className={i < 2 ? "font-semibold" : "text-muted"}>
                    <td className="px-3 py-1">{i + 1}. {r.name}</td>
                    <td className="px-2 text-right tabular-nums text-success">{r.wins}</td>
                    <td className="px-3 text-right tabular-nums text-error">{r.losses}</td>
                  </tr>))}
              </tbody>
            </table>
          ))}
        </section>
      )}

      {d.stages.length > 0 ? (
        // the playoff comes first once it exists: that is where the tournament is by then
        [...d.stages].sort((a, b) => Number(b.stage === "playoff") - Number(a.stage === "playoff")).map((s) => (
          <section key={`${s.stage}-${s.group}`} aria-label={heading(s)} className="space-y-3">
            <h2 className={s.stage === "main" ? "sr-only" : "font-semibold"}>{heading(s)}</h2>
            <div className="overflow-x-auto">
              <div className="flex min-w-max gap-6">
                {s.rounds.map((r) => (
                  <div key={r.round} className={`flex w-56 flex-col gap-3 ${s.stage === "group" ? "" : "justify-around"}`}>
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-muted">{label(s, r.round)}</h3>
                    {r.fixtures.filter((f) => !f.void).map((f) => (
                      <div key={f.id} className="card space-y-1 p-2">
                        {renderPlayer({ f, side: "a" })}{renderPlayer({ f, side: "b" })}
                        <TournamentScore key={`${f.id}:${f.score_status}:${f.score_a}:${f.score_b}:${f.counter_a}:${f.counter_b}`}
                          fixture={f} running={d.status === "running"} owner={d.is_owner} busy={blocked}
                          submit={(score, resolve) => void act(() => reportScore(d.id, f.id, score, resolve))} />
                        {d.is_owner && d.status === "running" && !f.winner && (f.score_status === "pending" || f.score_status === "disputed") && (
                          <button type="button" disabled={blocked} onClick={() => window.confirm(t("tn.confirmClearReports")) && void act(() => clearScoreReports(d.id, f.id))}
                            aria-label={t("tn.clearFixtureReports", { a: f.a?.name ?? "", b: f.b?.name ?? "" })}
                            className="min-h-10 w-full rounded px-2 text-right text-xs text-muted hover:text-error disabled:opacity-50">{t("tn.clearReports")}</button>
                        )}
                        {d.is_owner && (d.status === "running" || d.status === "finished") && f.winner && !f.bye && (
                          <button disabled={blocked} onClick={() => window.confirm(t("tn.confirmUndo")) && void act(() => undoResult(d.id, f.id))}
                            aria-label={`${t("tn.undo")}: ${f.a?.name} – ${f.b?.name}`} className="w-full rounded px-2 py-0.5 text-right text-xs text-muted hover:text-error">{t("tn.undo")}</button>
                        )}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          </section>
        ))
      ) : (
        <section aria-labelledby="en" className="card p-5">
          <h2 id="en" className="font-semibold">{t(teamMode ? "tn.teamEntries" : "tn.entries")}</h2>
          <ul className="mt-2 divide-y divide-line text-sm">
            {d.entries.map((e) => <li key={e.id} className="py-2">{e.name}</li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
