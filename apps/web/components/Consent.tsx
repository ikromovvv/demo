"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { answerConsent, getConsent, getToken, type ConsentInfo } from "@/lib/api";
import { LangSwitch, useI18n } from "@/lib/i18n";

/* The screen a third-party app sends people to. Nothing is redirected anywhere until the server has confirmed that the client and
   the redirect address belong together, and only after the person presses a button. */
export function Consent() {
  const { t } = useI18n();
  const [query, setQuery] = useState<string | null>(null);
  const [info, setInfo] = useState<ConsentInfo | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [signedIn, setSignedIn] = useState(true);
  useEffect(() => {
    const q = window.location.search.slice(1);
    setQuery(q);
    if (!getToken()) return setSignedIn(false);
    getConsent(q).then(setInfo).catch((e: Error) => setErr(e.message));
  }, []);
  const answer = (approve: boolean) => {
    setBusy(true);
    answerConsent(Object.fromEntries(new URLSearchParams(query ?? "")), approve)
      .then((r) => window.location.assign(r.redirect)).catch((e: Error) => { setBusy(false); setErr(e.message); });
  };
  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <main id="main" className="card-glow w-full max-w-sm p-7">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        {!signedIn ? (
          <>
            <p className="mt-6 text-sm">{t("cs.signIn")}</p>
            <Link href={`/login?next=${encodeURIComponent(`/oauth/authorize?${query}`)}`} className="btn-primary mt-4 block rounded-xl py-2.5 text-center text-sm font-semibold text-white">{t("login.submit")}</Link>
          </>
        ) : err ? (
          <p role="alert" className="mt-6 text-sm text-error">{err}</p>
        ) : !info ? (
          <p className="mt-6 text-sm text-muted" aria-live="polite">{t("mp.loading")}</p>
        ) : (
          <>
            <h1 className="mt-6 text-xl font-bold">{t("cs.title", { app: info.app })}</h1>
            <p className="mt-1 text-sm text-muted">{t("cs.by", { name: info.developer })}</p>
            <p className="mt-4 text-sm font-semibold">{t("cs.wants")}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              {info.scopes.map((s) => <li key={s}>{t(`cs.sc.${s}` as never)}</li>)}
            </ul>
            <p className="mt-3 text-xs text-muted">{t("cs.note", { host: info.redirect_host })}</p>
            <div className="mt-5 flex gap-3">
              <button disabled={busy} onClick={() => answer(false)} className="flex-1 rounded-xl border border-line py-2.5 text-sm disabled:opacity-60">{t("cs.deny")}</button>
              <button disabled={busy} onClick={() => answer(true)} className="btn-primary flex-1 rounded-xl py-2.5 text-sm font-semibold text-white disabled:opacity-60">{t("cs.allow")}</button>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
