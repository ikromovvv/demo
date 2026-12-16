"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  adminAudit, adminFlags, adminOverview, adminProcessing, adminReprocess, adminSetFlag, adminUser, adminUserAction, adminUsers, getMe,
  staffTicket, staffTicketAct, staffTickets,
  type AdminAudit, type AdminOverview, type AdminProcessing, type AdminUser, type AdminUserDetail, type Ticket,
} from "@/lib/api";
import { SupportFilePicker, SupportFiles } from "@/components/SupportAttachments";
import { useT, type Key } from "@/lib/i18n";
import { submitTicket, ticketFiles, type AttachmentTicket } from "@/lib/support-files";

const ALL_SCOPES = ["overview", "users", "processing", "audit", "flags", "support"] as const;
const TAB_LABEL: Record<string, Key> = { overview: "ad.overview", users: "ad.users", processing: "ad.processing", audit: "ad.audit", flags: "ad.flags", support: "ad.support" };
const field = "rounded-lg border border-line bg-surface px-3 py-1.5 text-sm";
const btn = "rounded-lg bg-primary px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50";
const mb = (n: number) => (n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${(n / 1e6).toFixed(1)} MB`);
const when = (s: string | null) => (s ? new Date(s).toLocaleString() : "—");

function Stat({ label, value, warn }: { label: string; value: string | number; warn?: boolean }) {
  return <div className="card p-4"><p className="text-xs text-muted">{label}</p><p className={`text-2xl font-bold ${warn ? "text-error" : ""}`}>{value}</p></div>;
}

function Overview() {
  const t = useT();
  const [o, setO] = useState<AdminOverview | null>(null);
  useEffect(() => { adminOverview().then(setO).catch(() => {}); }, []);
  if (!o) return <p className="text-muted">…</p>;
  const seen = o.render_agent_last_seen ? new Date(o.render_agent_last_seen * 1000).toLocaleString() : t("ad.never");
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label={`${t("ad.users")} · ${t("ad.total")}`} value={o.users.total} /><Stat label={t("ad.newWeek")} value={o.users.new_7d} />
        <Stat label={t("ad.pro")} value={o.users.pro} /><Stat label={t("ad.suspended")} value={o.users.suspended} warn={o.users.suspended > 0} />
        <Stat label="Matches" value={o.matches.total} /><Stat label={t("ad.held")} value={o.matches.held_or_flagged} />
        <Stat label={t("ad.appeals")} value={o.open_appeals} warn={o.open_appeals > 0} /><Stat label={t("ad.stuck")} value={o.demos.stuck_parsing} warn={o.demos.stuck_parsing > 0} />
        <Stat label={`Demos · ${t("ad.failed24")}`} value={o.demos.failed_24h} warn={o.demos.failed_24h > 0} /><Stat label={`Clips · ${t("ad.failed24")}`} value={o.clips.failed_24h} warn={o.clips.failed_24h > 0} />
        <Stat label={`${t("ad.storage")} · demos`} value={`${o.storage.demo_files} · ${mb(o.storage.demo_bytes)}`} /><Stat label={`${t("ad.storage")} · clips`} value={`${o.storage.clip_files} · ${mb(o.storage.clip_bytes)}`} />
      </div>
      <p className="text-sm text-muted">{t("ad.agentSeen")}: {seen}</p>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="card p-4"><h3 className="mb-2 font-semibold">Demos</h3><ul className="text-sm text-muted">{Object.entries(o.demos.by_status).map(([k, v]) => <li key={k}>{k}: {v}</li>)}</ul></div>
        <div className="card p-4"><h3 className="mb-2 font-semibold">Clips</h3><ul className="text-sm text-muted">{Object.entries(o.clips.by_status).map(([k, v]) => <li key={k}>{k}: {v}</li>)}</ul></div>
      </div>
    </div>
  );
}

function UserPanel({ id, canScopes, back }: { id: number; canScopes: boolean; back: () => void }) {
  const t = useT();
  const [u, setU] = useState<AdminUserDetail | null>(null);
  const [reason, setReason] = useState("");
  const [days, setDays] = useState("30");
  const [credits, setCredits] = useState("");
  const [scopes, setScopes] = useState<string[]>([]);
  const [err, setErr] = useState("");
  const load = useCallback(() => { adminUser(id).then((x) => { setU(x); setScopes(x.admin_scopes); setCredits(String(x.credits)); }).catch((e: Error) => setErr(e.message)); }, [id]);
  useEffect(load, [load]);
  if (!u) return <p className="text-muted">{err || "…"}</p>;
  const run = (body: Record<string, unknown>) => { setErr(""); adminUserAction(id, { ...body, reason }).then(() => { setReason(""); load(); }).catch((e: Error) => setErr(e.message)); };
  const ok = reason.trim().length >= 5;
  return (
    <div className="space-y-4">
      <button onClick={back} className="text-sm text-primary hover:underline">← {t("ad.back")}</button>
      <div className="card p-4">
        <h2 className="text-lg font-bold">{u.username} {!u.is_active && <span className="text-error">· {t("ad.suspended")}</span>}</h2>
        <p className="text-sm text-muted">{u.email || "—"} · {u.role}{u.is_staff ? " · staff" : ""} · credits {u.credits} · matches {u.matches} · devices {u.devices}</p>
        <p className="text-sm text-muted">joined {when(u.date_joined)} · last login {when(u.last_login)}{u.subscription_end ? ` · Pro until ${when(u.subscription_end)}` : ""}</p>
        <p className="text-xs text-muted">Steam {u.steam_id ?? "—"} · FACEIT {u.faceit ?? "—"} · 2FA {u.totp ? "on" : "off"}</p>
      </div>
      <div className="card space-y-3 p-4">
        <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("ad.reason")} aria-label={t("ad.reason")} maxLength={500} className={`${field} w-full`} />
        <div className="flex flex-wrap items-center gap-2">
          {u.is_active ? <button disabled={!ok} className={btn} onClick={() => run({ action: "suspend" })}>{t("ad.suspend")}</button>
            : <button disabled={!ok} className={btn} onClick={() => run({ action: "restore" })}>{t("ad.restore")}</button>}
          <label className="flex items-center gap-1 text-sm text-muted">{t("ad.grantPro")}
            <input value={days} onChange={(e) => setDays(e.target.value)} inputMode="numeric" className={`${field} w-20`} /></label>
          <button disabled={!ok} className={btn} onClick={() => run({ action: "grant_pro", days: Number(days) })}>{t("ad.apply")}</button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1 text-sm text-muted">{t("ad.setCredits")}
            <input value={credits} onChange={(e) => setCredits(e.target.value)} inputMode="numeric" className={`${field} w-24`} /></label>
          <button disabled={!ok} className={btn} onClick={() => run({ action: "set_credits", credits: Number(credits) })}>{t("ad.apply")}</button>
        </div>
        {canScopes && u.is_staff && (
          <fieldset className="flex flex-wrap items-center gap-3 border-t border-line pt-3">
            <legend className="text-sm text-muted">{t("ad.scopes")}</legend>
            {ALL_SCOPES.map((s) => (
              <label key={s} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={scopes.includes(s)} onChange={(e) => setScopes((x) => e.target.checked ? [...x, s] : x.filter((y) => y !== s))} />{s}</label>
            ))}
            <button disabled={!ok} className={btn} onClick={() => run({ action: "set_scopes", scopes })}>{t("ad.saveScopes")}</button>
          </fieldset>
        )}
        {err && <p role="alert" className="text-sm text-error">{err}</p>}
      </div>
      <div className="card p-4">
        <h3 className="mb-2 font-semibold">{t("ad.recent")}</h3>
        {u.audit.length === 0 ? <p className="text-sm text-muted">{t("ad.none")}</p> : <AuditTable rows={u.audit} />}
      </div>
    </div>
  );
}

function Users({ canScopes }: { canScopes: boolean }) {
  const t = useT();
  const [q, setQ] = useState("");
  const [susp, setSusp] = useState(false);
  const [rows, setRows] = useState<AdminUser[]>([]);
  const [open, setOpen] = useState<number | null>(null);
  useEffect(() => { const h = setTimeout(() => adminUsers(q, susp).then((r) => setRows(r.results)).catch(() => {}), 250); return () => clearTimeout(h); }, [q, susp, open]);
  if (open !== null) return <UserPanel id={open} canScopes={canScopes} back={() => setOpen(null)} />;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ad.search")} aria-label={t("ad.search")} className={`${field} min-w-0 flex-1`} />
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={susp} onChange={(e) => setSusp(e.target.checked)} />{t("ad.suspendedOnly")}</label>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted"><tr><th className="p-3">User</th><th>Email</th><th>Role</th><th>Joined</th><th>Last login</th></tr></thead>
          <tbody>{rows.map((u) => (
            <tr key={u.id} className="border-t border-line">
              <td className="p-3"><button onClick={() => setOpen(u.id)} className="font-semibold text-primary hover:underline">{u.username}</button>{!u.is_active && <span className="ml-2 text-error">{t("ad.suspended")}</span>}</td>
              <td>{u.email || "—"}</td><td>{u.role}{u.is_staff ? " · staff" : ""}</td><td>{when(u.date_joined)}</td><td>{when(u.last_login)}</td>
            </tr>))}</tbody>
        </table>
        {rows.length === 0 && <p className="p-4 text-sm text-muted">{t("ad.none")}</p>}
      </div>
    </div>
  );
}

function Processing() {
  const t = useT();
  const [p, setP] = useState<AdminProcessing | null>(null);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState("");
  const load = useCallback(() => { adminProcessing().then(setP).catch(() => {}); }, []);
  useEffect(load, [load]);
  if (!p) return <p className="text-muted">…</p>;
  const ok = reason.trim().length >= 5;
  return (
    <div className="space-y-5">
      <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("ad.reason")} aria-label={t("ad.reason")} maxLength={500} className={`${field} w-full`} />
      {err && <p role="alert" className="text-sm text-error">{err}</p>}
      <section className="card p-4">
        <h3 className="mb-2 font-semibold">{t("ad.demosProblem")}</h3>
        {p.demos.length === 0 ? <p className="text-sm text-muted">{t("ad.none")}</p> : (
          <ul className="space-y-2">{p.demos.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-2 border-t border-line pt-2 text-sm first:border-0 first:pt-0">
              <span className="font-semibold">#{d.id} {d.name}</span><span className="text-muted">{d.status} · {d.source} · {mb(d.size_bytes)} · tries {d.attempts} · {when(d.created_at)}</span>
              {d.error && <span className="w-full truncate text-xs text-error" title={d.error}>{d.error}</span>}
              {d.has_file ? <button disabled={!ok} className={`${btn} ml-auto`} onClick={() => { setErr(""); adminReprocess(d.id, reason).then(load).catch((e: Error) => setErr(e.message)); }}>{t("ad.reprocess")}</button>
                : <span className="ml-auto text-xs text-muted">{t("ad.noFile")}</span>}
            </li>))}</ul>)}
      </section>
      <section className="card p-4">
        <h3 className="mb-2 font-semibold">{t("ad.clipsQueue")}</h3>
        {p.clips.length === 0 ? <p className="text-sm text-muted">{t("ad.none")}</p> : (
          <ul className="space-y-1 text-sm">{p.clips.map((c) => (
            <li key={c.id}><span className="font-semibold">#{c.id}</span> match {c.match} · {c.kind} · {c.status} · tries {c.attempts}{c.agent ? ` · ${c.agent}` : ""} · {when(c.created_at)}{c.error && <span className="text-error"> · {c.error}</span>}</li>))}</ul>)}
      </section>
      <section className="card p-4">
        <h3 className="mb-2 font-semibold">{t("ad.agents")}</h3>
        {p.agents.length === 0 ? <p className="text-sm text-muted">{t("ad.none")}</p> : (
          <ul className="space-y-1 text-sm">{p.agents.map((a) => <li key={a.id}>{a.name} ({a.user}) · v{a.version || "?"} · {a.os} · {when(a.last_seen)} · {JSON.stringify(a.health)}</li>)}</ul>)}
      </section>
    </div>
  );
}

function AuditTable({ rows }: { rows: AdminAudit[] }) {
  return (
    <ul className="space-y-2 text-sm">{rows.map((a) => (
      <li key={a.id} className="border-t border-line pt-2 first:border-0 first:pt-0">
        <span className="font-semibold">{a.action}</span> <span className="text-muted">by {a.actor ?? "—"}{a.target_user ? ` → ${a.target_user}` : ""}{a.match ? ` · match #${a.match}` : ""} · {when(a.at)}</span>
        <p className="break-words text-xs text-muted">{JSON.stringify(a.detail)}</p>
      </li>))}</ul>
  );
}

function Audit() {
  const t = useT();
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [rows, setRows] = useState<AdminAudit[] | null>(null);
  const load = useCallback(() => { adminAudit(action, actor).then((r) => setRows(r.results)).catch(() => setRows([])); }, [action, actor]);
  useEffect(load, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input value={action} onChange={(e) => setAction(e.target.value)} placeholder={t("ad.filterAction")} aria-label={t("ad.filterAction")} className={field} />
        <input value={actor} onChange={(e) => setActor(e.target.value)} placeholder={t("ad.filterActor")} aria-label={t("ad.filterActor")} className={field} />
        <button className={btn} onClick={load}>{t("ad.filter")}</button>
      </div>
      <div className="card p-4">{rows === null ? "…" : rows.length === 0 ? <p className="text-sm text-muted">{t("ad.none")}</p> : <AuditTable rows={rows} />}</div>
    </div>
  );
}

function Flags() {
  const t = useT();
  const [flags, setFlags] = useState<{ key: string; description: string; enabled: boolean }[]>([]);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState("");
  const load = useCallback(() => { adminFlags().then((r) => setFlags(r.flags)).catch(() => {}); }, []);
  useEffect(load, [load]);
  const ok = reason.trim().length >= 5;
  return (
    <div className="space-y-3">
      <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder={t("ad.reason")} aria-label={t("ad.reason")} maxLength={500} className={`${field} w-full`} />
      {err && <p role="alert" className="text-sm text-error">{err}</p>}
      {flags.map((f) => (
        <div key={f.key} className="card flex flex-wrap items-center gap-3 p-4">
          <div className="min-w-0 flex-1"><p className="font-semibold">{f.key}</p><p className="text-sm text-muted">{f.description}</p></div>
          <span className={f.enabled ? "text-success" : "text-error"}>{f.enabled ? t("ad.on") : t("ad.off")}</span>
          <button disabled={!ok} className={btn} onClick={() => { setErr(""); adminSetFlag(f.key, !f.enabled, reason).then(() => { setReason(""); load(); }).catch((e: Error) => setErr(e.message)); }}>
            {f.enabled ? t("ad.off") : t("ad.on")}
          </button>
        </div>))}
    </div>
  );
}

function SupportDesk() {
  const t = useT();
  const [status, setStatus] = useState("active");
  const [q, setQ] = useState("");
  const [mine, setMine] = useState(false);
  const [rows, setRows] = useState<Ticket[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [open, setOpen] = useState<AttachmentTicket | null>(null);
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const detailRequest = useRef(0);
  const load = useCallback(() => { staffTickets(status, q, mine).then((r) => { setRows(r.results); setCounts(r.counts); }).catch(() => {}); }, [status, q, mine]);
  useEffect(() => { const h = setTimeout(load, 250); return () => clearTimeout(h); }, [load]);
  const openTicket = async (id: number) => {
    const request = ++detailRequest.current;
    setErr("");
    try {
      const detail = await staffTicket(id);
      if (request !== detailRequest.current) return;
      setBody("");
      setInternal(false);
      setOpen(detail);
    } catch (e) {
      if (request === detailRequest.current) setErr((e as Error).message);
    }
  };
  const act = async (request: () => Promise<AttachmentTicket>, form?: HTMLFormElement) => {
    setErr("");
    setBusy(true);
    try {
      setOpen(await request());
      if (form) {
        setBody("");
        form.reset();
      }
      load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  if (open) {
    return (
      <div className="space-y-3">
        <button disabled={busy} onClick={() => { setOpen(null); load(); }} className="text-sm text-primary hover:underline">← {t("ad.back")}</button>
        <div className="card p-4">
          <h2 className="text-lg font-bold">#{open.id} {open.subject}</h2>
          <p className="text-sm text-muted">{open.user} · {open.category} · {open.status}{open.assignee ? ` · → ${open.assignee}` : ""}{open.match ? ` · match #${open.match}` : ""}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button disabled={busy} className={btn} onClick={() => void act(() => staffTicketAct(open.id, { assign: "me" }))}>{t("ad.assignMe")}</button>
            {open.status === "closed" ? <button disabled={busy} className={btn} onClick={() => void act(() => staffTicketAct(open.id, { status: "open" }))}>{t("ad.reopenT")}</button> : <button disabled={busy} className={btn} onClick={() => void act(() => staffTicketAct(open.id, { status: "closed" }))}>{t("ad.closeT")}</button>}
          </div>
        </div>
        <ul className="space-y-2">{open.messages.map((m) => (
          <li key={m.id} className={`card p-3 text-sm ${m.internal ? "border-warning/50" : m.from_staff ? "border-primary/40" : ""}`}>
            <p className="text-xs text-muted">{m.author ?? "—"}{m.from_staff ? " (staff)" : ""}{m.internal ? " · internal" : ""} · {when(m.at)}</p>
            <p className="whitespace-pre-wrap break-words">{m.body}</p>
            <SupportFiles files={m.attachments} ticketId={open.id} staff />
          </li>))}</ul>
        <form key={open.id} className="card space-y-2 p-4" onSubmit={(e) => {
          e.preventDefault();
          const form = e.currentTarget;
          if (!busy && body.trim()) {
            const files = ticketFiles(form);
            void act(() => submitTicket({ body, internal }, files, open.id, true), form);
          }
        }}>
          <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={4} maxLength={4000} aria-label={t("sp.reply")} className={`${field} w-full`} disabled={busy} />
          <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={internal} disabled={busy} onChange={(e) => setInternal(e.target.checked)} />{t("ad.internal")}</label>
          <SupportFilePicker disabled={busy} />
          {err && <p role="alert" className="text-sm text-error">{err}</p>}
          <button disabled={busy || !body.trim()} className={btn}>{t("ad.sendReply")}</button>
        </form>
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {["active", "open", "answered", "closed"].map((s) => (
          <button key={s} aria-pressed={status === s} onClick={() => setStatus(s)} className={`rounded-lg px-3 py-1.5 text-sm ${status === s ? "bg-primary font-semibold text-white" : "border border-line text-muted"}`}>
            {s === "active" ? t("ad.active") : t(`sp.${s}` as Key)}{s !== "active" && counts[s] ? ` (${counts[s]})` : ""}
          </button>))}
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("ad.search")} aria-label={t("ad.search")} className={`${field} min-w-0 flex-1`} />
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />{t("ad.mine")}</label>
      </div>
      {err && <p role="alert" className="text-sm text-error">{err}</p>}
      <div className="card divide-y divide-line">
        {rows.length === 0 && <p className="p-4 text-sm text-muted">{t("ad.none")}</p>}
        {rows.map((r) => (
          <button key={r.id} onClick={() => void openTicket(r.id)} className="block w-full p-3 text-left hover:bg-elevated">
            <span className="font-semibold">#{r.id} {r.subject}</span>
            <span className="block text-xs text-muted">{r.user} · {r.category} · <span className={r.status === "open" ? "text-error" : ""}>{r.status}</span>{r.assignee ? ` · → ${r.assignee}` : ""} · {when(r.updated_at)}</span>
          </button>))}
      </div>
    </div>
  );
}

export default function AdminPage() {
  const t = useT();
  const [scopes, setScopes] = useState<string[] | null>(null);
  const [tab, setTab] = useState("");
  const [isSuper, setIsSuper] = useState(false);
  useEffect(() => {
    getMe().then((m) => { const s = m.admin_scopes ?? []; setScopes(s); setTab(s[0] ?? ""); setIsSuper(s.length === ALL_SCOPES.length); }).catch(() => setScopes([]));
  }, []);
  if (scopes === null) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  if (scopes.length === 0) return <p className="card p-6 text-muted">{t("ad.denied")}</p>;
  return (
    <div className="space-y-5">
      <header><h1 className="text-2xl font-bold">{t("ad.title")}</h1><p className="text-sm text-muted">{t("ad.lead")}</p></header>
      <div role="tablist" aria-label={t("ad.title")} className="flex flex-wrap gap-2">
        {ALL_SCOPES.filter((s) => scopes.includes(s)).map((s) => (
          <button key={s} role="tab" aria-selected={tab === s} onClick={() => setTab(s)}
            className={`rounded-lg px-3 py-1.5 text-sm ${tab === s ? "bg-primary font-semibold text-white" : "border border-line text-muted hover:text-ink"}`}>{t(TAB_LABEL[s])}</button>))}
      </div>
      {tab === "overview" && <Overview />}
      {tab === "users" && <Users canScopes={isSuper} />}
      {tab === "processing" && <Processing />}
      {tab === "audit" && <Audit />}
      {tab === "flags" && <Flags />}
      {tab === "support" && <SupportDesk />}
    </div>
  );
}
