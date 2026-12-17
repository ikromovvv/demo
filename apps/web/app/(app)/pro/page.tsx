"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import { Check, Crown } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { cancelPro, getBilling, redeemPromo, resumePro, type BillingState } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const GB = 1024 ** 3;

export default function ProPage() {
  const { t } = useI18n();
  const format = useRegionalFormats();
  const [b, setB] = useState<BillingState | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const load = useCallback(() => { getBilling().then(setB).catch(() => {}); }, []);
  useEffect(load, [load]);
  if (!b) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const act = (p: Promise<BillingState>, ok?: string) => p.then((s) => { setB(s); setMsg(ok ? { ok: true, text: ok } : null); }).catch((e: Error) => setMsg({ ok: false, text: e.message }));
  const rows: [string, (l: BillingState["plans"]["free"]) => string][] = [
    [t("pro.storage"), (l) => `${format.number(Math.round(l.storage_bytes / GB))} GB`],
    [t("pro.apiKeys"), (l) => format.number(l.api_keys)],
    [t("pro.webhooks"), (l) => format.number(l.webhooks)],
    [t("pro.ai"), (l) => `×${format.number(l.ai_budget_x)}`],
  ];
  const sub = b.subscription;
  const date = (s: string) => format.date(s, { dateStyle: "medium" });
  return (
    <div className="space-y-6">
      <header>
        <h1 className="flex items-center gap-2 text-2xl font-bold"><Crown className="text-warning" aria-hidden="true" /> {t("pro.title")}</h1>
        <p className="text-sm text-muted">{t("pro.lead")}</p>
      </header>

      <section aria-labelledby="cur" className="card p-5">
        <h2 id="cur" className="font-semibold">{t("pro.current")}: {b.plan === "pro" ? "Pro" : t("pro.free")}</h2>
        {sub?.active ? (
          <div className="mt-2 text-sm">
            <p>{t(sub.cancel_at_period_end ? "pro.endsOn" : "pro.activeTo", { date: date(sub.period_end) })}</p>
            <button onClick={() => act(sub.cancel_at_period_end ? resumePro() : cancelPro())} className="mt-2 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold">
              {t(sub.cancel_at_period_end ? "pro.resume" : "pro.cancel")}
            </button>
            <p className="mt-1 text-xs text-muted">{t("pro.cancelNote")}</p>
          </div>
        ) : b.plan === "pro" ? <p className="mt-2 text-sm text-muted">{t("pro.manual")}</p> : <p className="mt-2 text-sm text-muted">{t("pro.expired")}</p>}
      </section>

      <section aria-labelledby="cmp" className="card overflow-x-auto p-5">
        <h2 id="cmp" className="mb-3 font-semibold">{t("pro.compare")}</h2>
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted"><tr><th scope="col" /><th scope="col">{t("pro.free")}</th><th scope="col" className="text-primary">Pro</th></tr></thead>
          <tbody>
            {rows.map(([label, f]) => <tr key={label} className="border-t border-line"><th scope="row" className="py-2 font-normal">{label}</th><td>{f(b.plans.free)}</td><td className="font-semibold">{f(b.plans.pro)}</td></tr>)}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-muted">{t("pro.placeholder")}</p>
      </section>

      <section aria-labelledby="promo" className="card p-5">
        <h2 id="promo" className="font-semibold">{t("pro.promo")}</h2>
        <p className="mb-3 text-sm text-muted">{b.provider ? "" : t("pro.noPay")}</p>
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setMsg(null); act(redeemPromo(code.trim()), t("pro.redeemed")).then(() => setCode("")); }}>
          <input value={code} onChange={(e) => setCode(e.target.value)} maxLength={32} aria-label={t("pro.promo")} placeholder="PROMO-CODE"
            className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm uppercase" />
          <button disabled={code.trim().length < 3} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("pro.apply")}</button>
        </form>
        {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 flex items-center gap-1 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.ok && <Check size={14} aria-hidden="true" />}{msg.text}</p>}
      </section>

      <section aria-labelledby="hist" className="card p-5">
        <h2 id="hist" className="mb-2 font-semibold">{t("pro.history")}</h2>
        {b.history.length === 0 ? <p className="text-sm text-muted">{t("pro.noHistory")}</p> : (
          <ul className="divide-y divide-line text-sm">
            {b.history.map((h) => <li key={h.id} className="flex justify-between gap-3 py-2"><span>{h.note || h.kind}</span><span className="text-muted">+{h.days} {t("pro.days")} · {date(h.created_at)}</span></li>)}
          </ul>
        )}
      </section>
    </div>
  );
}
