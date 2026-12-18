"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { answerInvite, createTeam, getToken, listTeams, myInvites, type TeamRow } from "@/lib/api";
import { useT } from "@/lib/i18n";

export default function TeamsPage() {
  const t = useT();
  const [teams, setTeams] = useState<TeamRow[] | null>(null);
  const [invites, setInvites] = useState<Awaited<ReturnType<typeof myInvites>>["results"]>([]);
  const [name, setName] = useState("");
  const [tag, setTag] = useState("");
  const [err, setErr] = useState("");
  const [anon, setAnon] = useState(false);
  const load = useCallback(() => {
    if (!getToken()) return setAnon(true);
    listTeams().then((r) => setTeams(r.results)).catch(() => setAnon(true));
    myInvites().then((r) => setInvites(r.results)).catch(() => {});
  }, []);
  useEffect(load, [load]);
  if (anon) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (!teams) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("nav.teams")}</h1>
        <p className="text-sm text-muted">{t("tm.lead")}</p>
      </header>

      {invites.length > 0 && (
        <section aria-labelledby="inv" className="card-glow p-5">
          <h2 id="inv" className="font-semibold">{t("tm.invites")}</h2>
          <p id="team-invite-privacy" className="mt-2 text-xs text-muted">{t("tm.shareNote")}</p>
          <ul className="mt-2 divide-y divide-line">
            {invites.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
                <span className="flex-1">{t("tm.inviteText", { from: i.from, team: i.team, role: t(`tm.role.${i.role}` as never) })}</span>
                <button aria-describedby="team-invite-privacy" onClick={() => answerInvite(i.id, true).then(load).catch((e) => setErr(e.message))} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white">{t("tm.accept")}</button>
                <button onClick={() => answerInvite(i.id, false).then(load)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("tm.decline")}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {teams.map((m) => (
          <li key={m.id}>
            <Link href={`/teams/${m.id}`} className="card block p-4 hover:border-primary">
              <p className="font-semibold">{m.name} {m.tag && <span className="ml-1 rounded bg-elevated px-1.5 py-0.5 font-mono text-[11px] text-muted">{m.tag}</span>}</p>
              <p className="mt-1 text-sm text-muted">{t(`tm.role.${m.role}` as never)} · {t("tm.members", { n: m.members })}</p>
            </Link>
          </li>
        ))}
        {!teams.length && <li className="card p-5 text-sm text-muted">{t("tm.none")}</li>}
      </ul>

      <form className="card flex flex-wrap items-end gap-3 p-5" onSubmit={(e) => { e.preventDefault(); setErr(""); createTeam(name, tag).then(() => { setName(""); setTag(""); load(); }).catch((x) => setErr(x.message)); }}>
        <label className="text-sm">{t("tm.name")}
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={64} className="mt-1 block w-56 rounded-lg border border-line bg-surface px-3 py-2 focus:border-primary focus:outline-none" />
        </label>
        <label className="text-sm">{t("tm.tag")}
          <input value={tag} onChange={(e) => setTag(e.target.value)} maxLength={8} className="mt-1 block w-24 rounded-lg border border-line bg-surface px-3 py-2 font-mono focus:border-primary focus:outline-none" />
        </label>
        <button disabled={name.trim().length < 2} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("tm.create")}</button>
        {err && <p role="alert" className="w-full text-sm text-error">{err}</p>}
      </form>
    </div>
  );
}
