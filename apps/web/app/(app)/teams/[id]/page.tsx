"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { TeamComparison } from "@/components/TeamComparison";
import {
  cancelInvite, disbandTeam, getTeam, getTeamAnalytics, getToken, inviteToTeam, removeMember, setMemberRole, setShareStats, SESSION_CHANGED, TOKEN_KEY,
  type Agg, type TeamAnalytics, type TeamDetail, type TeamRole,
} from "@/lib/api";
import { watchFriendSession, type FriendSession } from "@/lib/friend-session";
import { useT } from "@/lib/i18n";
import { comparisonAccessDenied } from "@/lib/team-comparison";

const f = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : v.toFixed(d));
const delta = (a: Agg | null | undefined, b: Agg | null | undefined) => (a?.rating != null && b?.rating != null ? a.rating - b.rating : null);

export default function TeamPage() {
  const { id } = useParams<{ id: string }>();
  const t = useT();
  const [session, setSession] = useState<FriendSession>();
  const [foregroundRevision, setForegroundRevision] = useState(0);
  useEffect(() => {
    const watcher = watchFriendSession(getToken, setSession);
    const changed = () => watcher.sync(true);
    const foreground = () => {
      if (document.visibilityState !== "visible") return;
      watcher.sync();
      setForegroundRevision((n) => n + 1);
    };
    const stored = (event: StorageEvent) => {
      if (event.key === TOKEN_KEY || event.key === null) changed();
    };
    window.addEventListener("storage", stored);
    window.addEventListener("focus", foreground);
    window.addEventListener(SESSION_CHANGED, changed);
    document.addEventListener("visibilitychange", foreground);
    watcher.sync();
    return () => {
      watcher.dispose();
      window.removeEventListener("storage", stored);
      window.removeEventListener("focus", foreground);
      window.removeEventListener(SESSION_CHANGED, changed);
      document.removeEventListener("visibilitychange", foreground);
    };
  }, []);
  if (!session) return <p className="card p-6 text-muted" role="status">{t("mp.loading")}</p>;
  if (!session.signedIn || !session.isCurrent()) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  return <TeamSession key={`${session.revision}:${id}`} id={id} foregroundRevision={foregroundRevision} isCurrent={session.isCurrent} />;
}

function TeamSession({ id, foregroundRevision, isCurrent }: { id: string; foregroundRevision: number; isCurrent: FriendSession["isCurrent"] }) {
  const router = useRouter();
  const t = useT();
  const [revision, setRevision] = useState(0);
  const requestRevision = `${foregroundRevision}:${revision}`;
  const [loaded, setLoaded] = useState<{ revision: string; team: TeamDetail | null }>();
  const [analytics, setAnalytics] = useState<{ revision: string; data: TeamAnalytics | null; forbidden?: boolean }>();
  const [accessWarning, setAccessWarning] = useState(false);
  const [err, setErr] = useState("");
  const [uname, setUname] = useState("");
  const [role, setRole] = useState<TeamRole>("member");
  const busyRef = useRef(false);
  const [busy, setBusy] = useState(false);
  const reload = () => setRevision((n) => n + 1);

  useEffect(() => {
    if (!isCurrent()) return;
    const controller = new AbortController();
    const active = () => !controller.signal.aborted && isCurrent();
    getTeam(id, controller.signal).then((team) => {
      if (!active()) return;
      setLoaded({ revision: requestRevision, team });
      if (team.my_role === "owner" || team.my_role === "coach") {
        getTeamAnalytics(id, controller.signal)
          .then((data) => { if (active()) setAnalytics({ revision: requestRevision, data }); })
          .catch((error) => {
            if (active()) setAnalytics({ revision: requestRevision, data: null, forbidden: comparisonAccessDenied(error) });
          });
      }
    }).catch(() => { if (active()) setLoaded({ revision: requestRevision, team: null }); });
    return () => controller.abort();
  }, [id, isCurrent, requestRevision]);

  async function act(task: () => Promise<unknown>) {
    if (busyRef.current || !isCurrent()) return;
    busyRef.current = true;
    setBusy(true);
    setErr("");
    try {
      await task();
    } catch (error) {
      if (isCurrent()) setErr(error instanceof Error ? error.message : t("cmp.failed"));
    } finally {
      busyRef.current = false;
      if (isCurrent()) {
        reload();
        setBusy(false);
      }
    }
  }

  const current = loaded?.revision === requestRevision ? loaded : undefined;
  const an = analytics?.revision === requestRevision ? analytics.data : null;
  const analyticsFailed = analytics?.revision === requestRevision && !analytics.data;
  const mayCompare = analytics?.revision !== requestRevision || !analytics.forbidden;
  const team = current?.team;
  if (!isCurrent()) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (current && !team) return <p className="card p-6 text-muted">{t("tm.missing")}</p>;
  if (!team) return <div className="card space-y-2 p-6">
    {accessWarning && <p role="alert" className="text-sm text-error">{t("cmp.forbidden")}</p>}
    <p className="text-muted" aria-live="polite">{t("mp.loading")}</p>
  </div>;
  const owner = team.my_role === "owner";
  const myId = team.my_user_id;
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{team.name} {team.tag && <span className="ml-1 font-mono text-base text-muted">[{team.tag}]</span>}</h1>
          <p className="text-sm text-muted">{t("tm.you", { role: t(`tm.role.${team.my_role}` as never) })}</p>
        </div>
        {owner && <button disabled={busy} onClick={() => { if (window.confirm(t("tm.disband", { name: team.name }))) void act(async () => { await disbandTeam(team.id); if (isCurrent()) router.push("/teams"); }); }}
          className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("tm.disbandBtn")}</button>}
      </header>
      {err && <p role="alert" className="text-sm text-error">{err}</p>}
      {(accessWarning || !mayCompare) && <p role="alert" className="text-sm text-error">{t("cmp.forbidden")}</p>}

      <section aria-labelledby="roster" className="card p-5">
        <h2 id="roster" className="font-semibold">{t("tm.roster")}</h2>
        <ul className="mt-2 divide-y divide-line">
          {team.roster.map((r) => (
            <li key={r.user_id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <span className="flex-1 font-semibold">{r.name}</span>
              {owner && r.role !== "owner" ? (
                <select aria-label={t("tm.roleOf", { name: r.name })} value={r.role} disabled={busy} onChange={(e) => { const next = e.target.value as TeamRole; void act(() => setMemberRole(team.id, r.user_id, next)); }}
                  className="rounded-lg border border-line bg-surface px-2 py-1 text-xs">
                  <option value="member">{t("tm.role.member")}</option><option value="coach">{t("tm.role.coach")}</option>
                </select>
              ) : <span className="text-xs text-muted">{t(`tm.role.${r.role}` as never)}</span>}
              {!r.share_stats && <span className="text-xs text-muted">{t("tm.hidden")}</span>}
              {r.role !== "owner" && (owner || r.user_id === myId) && (
                <button disabled={busy} onClick={() => { if (window.confirm(t("tm.removeConfirm", { name: r.name }))) void act(() => removeMember(team.id, r.user_id)); }}
                  className="rounded-lg border border-line px-2.5 py-1 text-xs hover:border-error hover:text-error">{owner && r.user_id !== myId ? t("tm.remove") : t("tm.leave")}</button>
              )}
            </li>
          ))}
        </ul>
        {myId && team.my_role !== "owner" && (
          <label className="mt-3 flex cursor-pointer items-center gap-2 text-sm">
            <input type="checkbox" checked={team.my_share_stats} className="h-4 w-4 accent-primary" disabled={busy} onChange={(e) => { const checked = e.target.checked; void act(() => setShareStats(team.id, myId, checked)); }} />
            {t("tm.share")}
          </label>
        )}
      </section>

      {owner && (
        <section aria-labelledby="invite" className="card p-5">
          <h2 id="invite" className="font-semibold">{t("tm.inviteTitle")}</h2>
          <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); void act(async () => { await inviteToTeam(team.id, uname, role); if (isCurrent()) setUname(""); }); }}>
            <label className="text-sm">{t("tm.username")}
              <input value={uname} onChange={(e) => setUname(e.target.value)} className="mt-1 block w-48 rounded-lg border border-line bg-surface px-3 py-2 focus:border-primary focus:outline-none" />
            </label>
            <select aria-label={t("tm.roleLabel")} value={role} onChange={(e) => setRole(e.target.value as TeamRole)} className="rounded-lg border border-line bg-surface px-2 py-2 text-sm">
              <option value="member">{t("tm.role.member")}</option><option value="coach">{t("tm.role.coach")}</option>
            </select>
            <button disabled={busy || !uname.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("tm.invite")}</button>
          </form>
          {!!team.invites?.length && (
            <ul className="mt-3 text-sm text-muted">
              {team.invites.map((i) => (
                <li key={i.id} className="flex items-center gap-2 py-1">{i.username} · {t(`tm.role.${i.role}` as never)} · {t("tm.pending")}
                  <button disabled={busy} onClick={() => void act(() => cancelInvite(team.id, i.id))} className="text-xs hover:text-error">{t("tm.cancel")}</button></li>
              ))}
            </ul>
          )}
        </section>
      )}

      {!busy && mayCompare && (team.my_role === "owner" || team.my_role === "coach") &&
        <TeamComparison key={requestRevision} teamId={team.id} analytics={an} analyticsFailed={analyticsFailed}
          retryAnalytics={reload} revalidateAccess={() => { setAccessWarning(true); reload(); }} isCurrent={isCurrent} />}

      {an && !busy && (
        <section aria-labelledby="coach" className="space-y-3">
          <h2 id="coach" className="text-lg font-bold">{t("tm.dash")}</h2>
          <p className="text-sm text-muted">{t("tm.dashHelp")}</p>
          <div className="card overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs uppercase text-muted">
                <tr>{[t("lb.player"), t("an.matches"), t("an.rating"), t("tm.form"), "K/D", "ADR", "KAST"].map((h) => <th key={h} scope="col" className="px-4 py-2.5 font-semibold">{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-line font-mono">
                {an.members.map((m) => {
                  const d = delta(m.last5, m.previous5);
                  return (
                    <tr key={m.user_id}>
                      <th scope="row" className="px-4 py-2.5 text-left font-sans font-semibold">{m.name} <span className="font-normal text-muted">· {t(`tm.role.${m.role}` as never)}</span></th>
                      {m.shared ? (
                        <>
                          <td className="px-4 py-2.5">{m.career?.matches ?? 0}</td>
                          <td className="px-4 py-2.5">{f(m.career?.rating)}</td>
                          <td className="px-4 py-2.5">
                            {d === null ? "—" : <span className={d >= 0 ? "text-success" : "text-error"}>{d >= 0 ? "▲" : "▼"} {Math.abs(d).toFixed(2)}</span>}
                            {m.attention && <span className="ml-2 rounded bg-warning/15 px-1.5 py-0.5 font-sans text-[10px] font-bold uppercase text-warning">{t("tm.attention")}</span>}
                          </td>
                          <td className="px-4 py-2.5">{f(m.career?.kd)}</td>
                          <td className="px-4 py-2.5">{f(m.career?.adr, 1)}</td>
                          <td className="px-4 py-2.5">{m.career?.kast_pct == null ? "—" : `${f(m.career.kast_pct, 1)}%`}</td>
                        </>
                      ) : <td colSpan={6} className="px-4 py-2.5 font-sans text-muted">{t("tm.hidden")}</td>}
                    </tr>
                  );
                })}
                {an.team && (
                  <tr className="bg-elevated/40"><th scope="row" className="px-4 py-2.5 text-left font-sans font-semibold">{t("tm.avg")}</th>
                    <td className="px-4 py-2.5">{an.team.matches}</td><td className="px-4 py-2.5">{f(an.team.rating)}</td><td className="px-4 py-2.5">—</td>
                    <td className="px-4 py-2.5">{f(an.team.kd)}</td><td className="px-4 py-2.5">{f(an.team.adr, 1)}</td><td className="px-4 py-2.5">{an.team.kast_pct == null ? "—" : `${f(an.team.kast_pct, 1)}%`}</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
