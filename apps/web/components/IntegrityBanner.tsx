"use client";

import { useEffect, useState } from "react";
import { getIntegrity, openAppeal, type IntegrityDto } from "@/lib/api";
import { useT } from "@/lib/i18n";

/** Shown to a player on their own match only when it is held out of the rankings or flagged: says so plainly and offers an appeal. */
export function IntegrityBanner({ matchId }: { matchId: string | number }) {
  const t = useT();
  const [d, setD] = useState<IntegrityDto | null>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const load = () => { getIntegrity(matchId).then(setD).catch(() => setD(null)); };
  useEffect(load, [matchId]);
  if (!d || (d.status === "ok" && d.appeals.length === 0)) return null;
  const last = d.appeals[0];
  const send = (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    openAppeal(matchId, text.trim()).then(() => { setOpen(false); setText(""); load(); }).catch((x: Error) => setErr(x.message));
  };
  return (
    <section aria-labelledby="ib" className="card border-warning/40 p-4 text-sm">
      <h2 id="ib" className="font-semibold text-warning">{t(d.status === "flagged" ? "ib.flagged" : d.status === "held" ? "ib.held" : "ib.cleared")}</h2>
      {d.status !== "ok" && <p className="mt-1 text-muted">{t("ib.explain")}</p>}
      {last && (
        <p className="mt-2" role="status">
          {t(`ib.ap.${last.status}` as never)}
          {last.decision_note && <span className="block text-muted">{t("ib.note")}: {last.decision_note}</span>}
        </p>
      )}
      {d.can_appeal && !open && <button onClick={() => setOpen(true)} className="mt-3 rounded-lg border border-primary px-3 py-1.5 text-xs font-semibold text-primary">{t("ib.appeal")}</button>}
      {open && (
        <form onSubmit={send} className="mt-3 space-y-2">
          <label className="block text-xs text-muted">{t("ib.why")}
            <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} rows={3} required minLength={10}
              className="mt-1 w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink focus:border-primary focus:outline-none" />
          </label>
          <div className="flex items-center gap-3">
            <button disabled={text.trim().length < 10} className="rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50">{t("ib.send")}</button>
            <button type="button" onClick={() => setOpen(false)} className="text-xs text-muted">{t("ib.cancel")}</button>
            {err && <span role="alert" className="text-xs text-error">{err}</span>}
          </div>
        </form>
      )}
    </section>
  );
}
