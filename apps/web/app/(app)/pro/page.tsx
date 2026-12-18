"use client";

import { useRegionalFormats } from "@/lib/RegionalContext";
import { Check, Crown } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useAccount } from "@/components/AppShell";
import { cancelPro, getBilling, getToken, redeemPromo, resumePro, type BillingState } from "@/lib/api";
import { billingSponsor } from "@/lib/billingSponsor";
import { useI18n } from "@/lib/i18n";

const GB = 1024 ** 3;

export default function ProPage() {
  const { sessionEpoch } = useAccount();
  return <ProContent key={sessionEpoch} />;
}

function ProContent() {
  const { lang, t } = useI18n();
  const format = useRegionalFormats();
  const [b, setB] = useState<BillingState | null>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const session = useRef<string | null>(null);
  const read = useRef<AbortController | null>(null);
  const mutation = useRef<AbortController | null>(null);
  useEffect(() => {
    const token = getToken();
    session.current = token;
    if (!token) return;
    const controller = new AbortController();
    read.current = controller;
    const isCurrent = () => !controller.signal.aborted && getToken() === token;
    getBilling(controller.signal).then((state) => {
      if (isCurrent()) setB(state);
    }).catch(() => {
      if (isCurrent()) setFailed(true);
    });
    return () => {
      controller.abort();
      mutation.current?.abort();
      session.current = null;
    };
  }, [attempt]);

  async function act(request: (signal: AbortSignal) => Promise<BillingState>, ok?: string) {
    const token = session.current;
    if (!token || token !== getToken() || mutation.current) return;
    read.current?.abort();
    const controller = new AbortController();
    mutation.current = controller;
    const isCurrent = () => !controller.signal.aborted && getToken() === token;
    setBusy(true);
    setMsg(null);
    setB((state) => state && { ...state, sponsor: undefined });
    try {
      const state = await request(controller.signal);
      if (!isCurrent()) return;
      setB({ ...state, sponsor: undefined });
      setMsg(ok ? { ok: true, text: ok } : null);
      if (ok) setCode("");
    } catch (error) {
      if (isCurrent()) setMsg({ ok: false, text: (error as Error).message });
    } finally {
      if (mutation.current === controller) {
        mutation.current = null;
        if (isCurrent()) setBusy(false);
      }
    }
  }

  if (failed) return (
    <div className="card space-y-3 p-6">
      <p role="alert">{t("pro.title")} · {t("ml.failed")}</p>
      <button className="rounded-lg border border-line px-4 py-2" onClick={() => {
        setFailed(false);
        setAttempt((n) => n + 1);
      }}>{t("dash.retry")}</button>
    </div>
  );
  if (!b) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const rows: [string, (l: BillingState["plans"]["free"]) => string][] = [
    [t("pro.storage"), (l) => `${format.number(Math.round(l.storage_bytes / GB))} GB`],
    [t("pro.apiKeys"), (l) => format.number(l.api_keys)],
    [t("pro.webhooks"), (l) => format.number(l.webhooks)],
    [t("pro.ai"), (l) => `×${format.number(l.ai_budget_x)}`],
  ];
  const sub = b.subscription;
  const tier = b.operator_queue_tier;
  const queueTier = tier === "free" ? t("pro.free")
    : tier === "pro" ? "Pro" : tier === "team" ? t("pro.queueTeam") : null;
  const sponsor = billingSponsor(b, lang);
  const date = (s: string) => format.date(s, { dateStyle: "medium" });
  return (
    <div className="space-y-6">
      <header>
        <h1 className="flex items-center gap-2 text-2xl font-bold"><Crown className="text-warning" aria-hidden="true" /> {t("pro.title")}</h1>
        <p className="text-sm text-muted">{t("pro.lead")}</p>
      </header>

      <section aria-labelledby="cur" className="card p-5">
        <h2 id="cur" className="font-semibold">{t("pro.current")}: {b.plan === "pro" ? "Pro" : t("pro.free")}</h2>
        {queueTier && <p className="mt-2 text-sm text-muted">{t("pro.operatorQueueTier", { tier: queueTier })}</p>}
        {sub?.active ? (
          <div className="mt-2 text-sm">
            <p>{t(sub.cancel_at_period_end ? "pro.endsOn" : "pro.activeTo", { date: date(sub.period_end) })}</p>
            <button disabled={busy} onClick={() => void act(sub.cancel_at_period_end ? resumePro : cancelPro)} className="mt-2 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold disabled:opacity-50">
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
        <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (code.trim().length >= 3) void act((signal) => redeemPromo(code.trim(), signal), t("pro.redeemed")); }}>
          <input value={code} onChange={(e) => setCode(e.target.value)} maxLength={32} aria-label={t("pro.promo")} placeholder="PROMO-CODE"
            className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm uppercase" />
          <button disabled={busy || code.trim().length < 3} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("pro.apply")}</button>
        </form>
        {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 flex items-center gap-1 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.ok && <Check size={14} aria-hidden="true" />}{msg.text}</p>}
      </section>

      <section aria-labelledby="hist" className="card p-5">
        <h2 id="hist" className="mb-2 font-semibold">{t("pro.history")}</h2>
        {b.history.length === 0 ? <p className="text-sm text-muted">{t("pro.noHistory")}</p> : (
          <ul className="divide-y divide-line text-sm">
            {b.history.map((h) => {
              const label = h.kind === "payment" ? t("pro.payment")
                : h.kind === "refund" ? t("pro.refund")
                : h.kind === "promo" ? t("pro.promo")
                : h.kind === "admin" ? t("pro.adminGrant") : t("pro.planChange");
              const days = h.kind !== "refund" && Number.isSafeInteger(h.days) && h.days !== 0
                ? format.number(h.days, { style: "unit", unit: "day", unitDisplay: "long", signDisplay: "always" })
                : null;
              return (
                <li key={h.id} className="flex flex-wrap justify-between gap-x-3 gap-y-1 py-2">
                  <span>{label}</span>
                  <span className="text-muted">{days && <>{days} · </>}<time dateTime={h.created_at}>{date(h.created_at)}</time></span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {sponsor && (
        <aside aria-label={sponsor.disclosure} className="card min-w-0 space-y-1 p-5 [overflow-wrap:anywhere]">
          <p className="text-xs font-medium text-muted">{sponsor.disclosure}</p>
          <p className="text-sm font-semibold">{sponsor.name}</p>
          <p className="text-sm text-muted">{sponsor.message}</p>
        </aside>
      )}
    </div>
  );
}
