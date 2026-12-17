"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { createTournament, getToken, listTournaments, type TournamentBrief, type TournamentFormat, type TournamentMode } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useAccount } from "@/components/AppShell";
import { TournamentTeamSelect } from "@/components/TournamentTeamSelect";
import { tournamentList } from "@/lib/tournamentScores";
import { useT } from "@/lib/i18n";

const badge: Record<string, string> = {
  open: "bg-success/15 text-success", running: "bg-primary/15 text-primary", finished: "bg-surface text-muted", cancelled: "bg-surface text-muted",
};

export default function TournamentsPage() {
  const { sessionEpoch } = useAccount();
  return <TournamentList key={sessionEpoch} />;
}

function TournamentList() {
  const t = useT();
  const router = useRouter();
  const [rows, setRows] = useState<TournamentBrief[] | null>(null);
  const [supportsTeams, setSupportsTeams] = useState(false);
  const [listFailed, setListFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [mine, setMine] = useState(false);
  const [anon, setAnon] = useState(false);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [max, setMax] = useState(16);
  const [format, setFormat] = useState<TournamentFormat>("single");
  const [mode, setMode] = useState<TournamentMode>("solo");
  const [teamId, setTeamId] = useState<number>();
  const [busy, setBusy] = useState(false);
  const creating = useRef(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!getToken()) {
      setAnon(true);
      return;
    }
    const controller = new AbortController();
    setListFailed(false);
    listTournaments(mine, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      const list = tournamentList(data);
      setRows(list.rows);
      setSupportsTeams(list.supportsTeams);
    }).catch((error: { status?: number }) => {
      if (controller.signal.aborted) return;
      if (error.status === 401 || error.status === 403) setAnon(true);
      else setListFailed(true);
    });
    return () => controller.abort();
  }, [mine, attempt]);
  const teamMode = supportsTeams && mode === "team";
  if (anon) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  const make = (e: React.FormEvent) => {
    e.preventDefault();
    if (creating.current || name.trim().length < 3 || (teamMode && teamId === undefined)) return;
    creating.current = true;
    setBusy(true);
    setErr("");
    createTournament(name.trim(), format === "groups" ? Math.max(max, 8) : max, desc.trim(), format, teamMode ? teamId : undefined)
      .then((d) => router.push(`/tournaments/${d.id}`)).catch((x: Error) => setErr(x.message))
      .finally(() => { creating.current = false; setBusy(false); });
  };
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("nav.tournaments")}</h1>
        <p className="text-sm text-muted">{t("tn.lead")}</p>
      </header>

      <section aria-labelledby="new" className="card p-5">
        <h2 id="new" className="font-semibold">{t("tn.create")}</h2>
        <form onSubmit={make} className="mt-3 grid gap-3 sm:grid-cols-[2fr_1fr]">
          <label className="text-sm">{t("tn.name")}
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} required minLength={3}
              className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 focus:border-primary focus:outline-none" />
          </label>
          <label className="text-sm">{t(teamMode ? "tn.maxTeams" : "tn.max")}
            <select value={format === "groups" ? Math.max(max, 8) : max} onChange={(e) => setMax(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2">
              {(format === "groups" ? [8, 16, 32, 64] : [4, 8, 16, 32, 64]).map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          {supportsTeams && <label className="text-sm sm:col-span-2">{t("tn.mode")}
            <select value={mode} disabled={busy} onChange={(event) => {
              setMode(event.target.value as TournamentMode);
              setTeamId(undefined);
            }} className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2">
              <option value="solo">{t("tn.solo")}</option>
              <option value="team">{t("tn.team")}</option>
            </select>
          </label>}
          {teamMode && <div className="sm:col-span-2">
            <TournamentTeamSelect value={teamId} onChange={setTeamId} disabled={busy} />
          </div>}
          <label className="text-sm sm:col-span-2">{t("tn.format")}
            <select value={format} onChange={(e) => setFormat(e.target.value as TournamentFormat)} className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2">
              {(["single", "double", "groups"] as const).map((f) => <option key={f} value={f}>{t(`tn.f.${f}`)}</option>)}
            </select>
            <span className="mt-1 block text-xs text-muted">{t(teamMode && format === "groups" ? "tn.teamGroups" : `tn.fh.${format}`)}</span>
          </label>
          <label className="text-sm sm:col-span-2">{t("tn.desc")}
            <input value={desc} onChange={(e) => setDesc(e.target.value)} maxLength={500}
              className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 focus:border-primary focus:outline-none" />
          </label>
          <div className="sm:col-span-2 flex items-center gap-3">
            <button disabled={busy || name.trim().length < 3 || (teamMode && teamId === undefined)} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t(busy ? "tn.working" : "tn.make")}</button>
            {err && <p role="alert" className="text-sm text-error">{err}</p>}
          </div>
        </form>
      </section>

      <div role="tablist" className="flex gap-2 text-sm">
        {[false, true].map((m) => (
          <button key={String(m)} role="tab" aria-selected={mine === m} onClick={() => { if (m !== mine) { setRows(null); setMine(m); } }}
            className={`rounded-full px-3 py-1 ${mine === m ? "bg-primary text-white" : "bg-surface text-muted"}`}>{t(m ? "tn.mine" : "tn.all")}</button>
        ))}
      </div>

      {listFailed ? <p role="alert" className="card p-6">{t("tn.loadFailed")} <button onClick={() => setAttempt((n) => n + 1)} className="min-h-11 px-2 text-primary">{t("tn.refresh")}</button></p> : !rows ? <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>
        : rows.length === 0 ? <p className="card p-6 text-muted">{t("tn.empty")}</p>
        : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {rows.map((r) => (
              <li key={r.id}>
                <Link href={`/tournaments/${r.id}`} className="card block p-4 hover:border-primary">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-semibold">{r.name}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs ${badge[r.status]}`}>{t(`tn.st.${r.status}` as never)}</span>
                  </div>
                  <p className="mt-1 text-xs text-muted">{t(`tn.f.${r.format}`)} · {t(r.mode === "team" ? "tn.teams" : "tn.players", { n: r.players, max: r.max_players })} · {t("tn.by", { name: r.owner })}</p>
                  {r.champion && <p className="mt-1 text-sm">{t("tn.champion", { name: r.champion })}</p>}
                </Link>
              </li>
            ))}
          </ul>
        )}
    </div>
  );
}
