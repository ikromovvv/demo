"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { decideAppeal, getMe, getReviewQueue, reviewMatch, type ReviewMatchBrief, type ReviewQueue } from "@/lib/api";
import { useT } from "@/lib/i18n";

function Brief({ m }: { m: ReviewMatchBrief }) {
  const t = useT();
  return (
    <div className="text-xs text-muted">
      <Link href={`/matches/${m.id}`} className="font-semibold text-ink hover:text-primary">#{m.id} {m.map.replace("de_", "")}</Link>
      {" · "}{t("rv.risk")} {m.risk_score} · {m.verification} · {m.review_status}
      <ul className="mt-1 list-disc pl-5">{m.flags.map((f) => <li key={f.code}>{f.code} (+{f.weight}) {f.detail}</li>)}</ul>
    </div>
  );
}

export default function ReviewPage() {
  const t = useT();
  const [q, setQ] = useState<ReviewQueue | null>(null);
  const [denied, setDenied] = useState(false);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  const load = useCallback(() => {
    getMe().then((m) => { if (!m.is_staff) return setDenied(true); getReviewQueue().then(setQ).catch(() => setDenied(true)); }).catch(() => setDenied(true));
  }, []);
  useEffect(load, [load]);
  if (denied) return <p className="card p-6 text-muted">{t("rv.denied")}</p>;
  if (!q) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const done = (p: Promise<unknown>, key: string) => { setErr(""); p.then(() => { setNotes((n) => ({ ...n, [key]: "" })); load(); }).catch((e: Error) => setErr(e.message)); };
  const NoteBox = ({ k }: { k: string }) => (
    <input value={notes[k] ?? ""} onChange={(e) => setNotes((n) => ({ ...n, [k]: e.target.value }))} placeholder={t("rv.note")} aria-label={t("rv.note")} maxLength={500}
      className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-1.5 text-sm" />
  );
  const noteOk = (k: string) => (notes[k] ?? "").trim().length >= 5;
  return (
    <div className="space-y-6">
      <header><h1 className="text-2xl font-bold">{t("rv.title")}</h1><p className="text-sm text-muted">{t("rv.lead")}</p></header>
      {err && <p role="alert" className="text-sm text-error">{err}</p>}

      <section aria-labelledby="ap" className="card p-5">
        <h2 id="ap" className="font-semibold">{t("rv.appeals")} ({q.appeals.length})</h2>
        {q.appeals.length === 0 && <p className="mt-2 text-sm text-muted">{t("rv.none")}</p>}
        <ul className="mt-2 space-y-4">
          {q.appeals.map((a) => (
            <li key={a.id} className="rounded-xl border border-line p-3 text-sm">
              <p><span className="font-semibold">{a.user}</span>: {a.message}</p>
              <div className="mt-1"><Brief m={a.match} /></div>
              <div className="mt-2 flex flex-wrap gap-2">
                <NoteBox k={`a${a.id}`} />
                <button disabled={!noteOk(`a${a.id}`)} onClick={() => done(decideAppeal(a.id, "accept", notes[`a${a.id}`]), `a${a.id}`)} className="rounded-lg bg-success/20 px-3 py-1.5 text-xs font-semibold text-success disabled:opacity-40">{t("rv.accept")}</button>
                <button disabled={!noteOk(`a${a.id}`)} onClick={() => done(decideAppeal(a.id, "reject", notes[`a${a.id}`]), `a${a.id}`)} className="rounded-lg bg-error/20 px-3 py-1.5 text-xs font-semibold text-error disabled:opacity-40">{t("rv.reject")}</button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="un" className="card p-5">
        <h2 id="un" className="font-semibold">{t("rv.unreviewed", { n: q.threshold })} ({q.unreviewed.length})</h2>
        {q.unreviewed.length === 0 && <p className="mt-2 text-sm text-muted">{t("rv.none")}</p>}
        <ul className="mt-2 space-y-4">
          {q.unreviewed.map((m) => (
            <li key={m.id} className="rounded-xl border border-line p-3 text-sm">
              <Brief m={m} />
              <div className="mt-2 flex flex-wrap gap-2">
                <NoteBox k={`m${m.id}`} />
                <button disabled={!noteOk(`m${m.id}`)} onClick={() => done(reviewMatch(m.id, "cleared", notes[`m${m.id}`]), `m${m.id}`)} className="rounded-lg bg-success/20 px-3 py-1.5 text-xs font-semibold text-success disabled:opacity-40">{t("rv.clear")}</button>
                <button disabled={!noteOk(`m${m.id}`)} onClick={() => done(reviewMatch(m.id, "flagged", notes[`m${m.id}`]), `m${m.id}`)} className="rounded-lg bg-error/20 px-3 py-1.5 text-xs font-semibold text-error disabled:opacity-40">{t("rv.flag")}</button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
