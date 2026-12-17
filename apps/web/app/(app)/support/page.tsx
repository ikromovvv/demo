"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import { useCallback, useEffect, useState } from "react";
import { SupportFilePicker, SupportFiles } from "@/components/SupportAttachments";
import { closeTicket, myTicket, myTickets, type Ticket } from "@/lib/api";
import { useT, type Key } from "@/lib/i18n";
import { submitTicket, ticketFiles, type AttachmentTicket } from "@/lib/support-files";

const field = "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none";
const btn = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50";
const STATUS: Record<Ticket["status"], Key> = { open: "sp.open", answered: "sp.answered", closed: "sp.closed" };

function Thread({ id, back }: { id: number; back: () => void }) {
  const t = useT();
  const { date: when } = useRegionalFormats();
  const [d, setD] = useState<AttachmentTicket | null>(null);
  const [busy, setBusy] = useState(false);
  const [body, setBody] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => { myTicket(id).then(setD).catch((e: Error) => setErr(e.message)); }, [id]);
  if (!d) return <p className="text-muted">{err || "…"}</p>;
  const go = async (request: () => Promise<AttachmentTicket>, form?: HTMLFormElement) => {
    setErr("");
    setBusy(true);
    try {
      setD(await request());
      if (form) {
        setBody("");
        form.reset();
      }
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-3">
      <button onClick={back} disabled={busy} className="text-sm text-primary hover:underline">← {t("sp.back")}</button>
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <div className="min-w-0 flex-1"><h2 className="text-lg font-bold">{d.subject}</h2><p className="text-sm text-muted">{t(`sp.cat.${d.category}` as Key)} · {t(STATUS[d.status])}{d.match ? ` · match #${d.match}` : ""}</p></div>
        {d.status !== "closed" && <button disabled={busy} className="rounded-lg border border-line px-3 py-1.5 text-sm hover:border-primary" onClick={() => void go(() => closeTicket(d.id))}>{t("sp.close")}</button>}
      </div>
      <ul className="space-y-2">{d.messages.map((m) => (
        <li key={m.id} className={`card p-3 text-sm ${m.from_staff ? "border-primary/40" : ""}`}>
          <p className="text-xs text-muted">{m.from_staff ? t("sp.staff") : t("sp.you")} · {when(m.at)}</p>
          <p className="whitespace-pre-wrap break-words">{m.body}</p>
          <SupportFiles files={m.attachments} ticketId={d.id} />
        </li>))}</ul>
      <form className="card space-y-2 p-4" onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        if (!busy && body.trim()) {
          const files = ticketFiles(form);
          void go(() => submitTicket({ body }, files, d.id), form);
        }
      }}>
        {d.status === "closed" && <p className="text-xs text-muted">{t("sp.closedNote")}</p>}
        <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={4} maxLength={4000} aria-label={t("sp.reply")} className={field} disabled={busy} />
        <SupportFilePicker disabled={busy} />
        {err && <p role="alert" className="text-sm text-error">{err}</p>}
        <button disabled={busy || !body.trim()} className={btn}>{t("sp.reply")}</button>
      </form>
    </div>
  );
}

export default function SupportPage() {
  const t = useT();
  const { date: when } = useRegionalFormats();
  const [rows, setRows] = useState<Ticket[] | null>(null);
  const [cats, setCats] = useState<{ value: string }[]>([]);
  const [openId, setOpenId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const load = useCallback(() => { myTickets().then((r) => { setRows(r.results); setCats(r.categories); }).catch(() => setRows([])); }, []);
  useEffect(() => {
    load();
    const tid = Number(new URLSearchParams(window.location.search).get("ticket"));
    if (tid) setOpenId(tid);
  }, [load]);
  if (openId !== null) return <Thread key={openId} id={openId} back={() => { setOpenId(null); load(); }} />;

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setErr("");
    try {
      const m = String(f.get("match") ?? "").trim();
      const d = await submitTicket({
        subject: String(f.get("subject")), category: String(f.get("category")), body: String(f.get("body")),
        ...(m ? { match: Number(m) } : {}),
      }, ticketFiles(e.currentTarget));
      setCreating(false);
      setOpenId(d.id);
    } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end gap-3">
        <div className="min-w-0 flex-1"><h1 className="text-2xl font-bold">{t("sp.title")}</h1><p className="text-sm text-muted">{t("sp.lead")}</p></div>
        {!creating && <button className={btn} onClick={() => setCreating(true)}>{t("sp.new")}</button>}
      </header>
      {creating && (
        <form onSubmit={submit} className="card space-y-3 p-4">
          <div><label htmlFor="sp-sub" className="mb-1 block text-sm text-muted">{t("sp.subject")}</label><input id="sp-sub" name="subject" required minLength={3} maxLength={120} className={field} /></div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div><label htmlFor="sp-cat" className="mb-1 block text-sm text-muted">{t("sp.category")}</label>
              <select id="sp-cat" name="category" defaultValue="other" className={field}>{cats.map((c) => <option key={c.value} value={c.value}>{t(`sp.cat.${c.value}` as Key)}</option>)}</select></div>
            <div><label htmlFor="sp-match" className="mb-1 block text-sm text-muted">{t("sp.matchId")}</label><input id="sp-match" name="match" inputMode="numeric" pattern="[0-9]*" className={field} /></div>
          </div>
          <div><label htmlFor="sp-body" className="mb-1 block text-sm text-muted">{t("sp.message")}</label><textarea id="sp-body" name="body" required rows={5} maxLength={4000} className={field} /></div>
          <SupportFilePicker disabled={busy} />
          {err && <p role="alert" className="text-sm text-error">{err}</p>}
          <div className="flex gap-2"><button disabled={busy} className={btn}>{t("sp.send")}</button><button type="button" disabled={busy} className="rounded-lg border border-line px-4 py-2 text-sm" onClick={() => setCreating(false)}>×</button></div>
        </form>
      )}
      <div className="card divide-y divide-line">
        {rows === null ? <p className="p-4 text-muted">…</p> : rows.length === 0 ? <p className="p-4 text-sm text-muted">{t("sp.empty")}</p> : rows.map((r) => (
          <button key={r.id} disabled={busy} onClick={() => setOpenId(r.id)} className="block w-full p-3 text-left hover:bg-elevated">
            <span className="font-semibold">{r.subject}</span>
            <span className="block text-xs text-muted">{t(`sp.cat.${r.category}` as Key)} · <span className={r.status === "answered" ? "text-success" : ""}>{t(STATUS[r.status])}</span> · {when(r.updated_at)}</span>
          </button>))}
      </div>
    </div>
  );
}
