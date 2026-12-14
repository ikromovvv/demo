"use client";

import Link from "next/link";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { forgotPassword } from "@/lib/api";
import { LangSwitch, useT } from "@/lib/i18n";

export default function ForgotPasswordPage() {
  const t = useT();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await forgotPassword(String(new FormData(e.currentTarget).get("email")));
      setSent(true);
    } catch (err) {
      setError((err as Error).message === "Failed to fetch" ? t("err.api") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative grid min-h-dvh place-items-center px-4">
      <main id="main" className="card-glow w-full max-w-sm p-7">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        <h1 className="mt-6 text-xl font-bold">{t("pw.forgotTitle")}</h1>
        {sent ? (
          <p role="status" className="mt-3 text-sm text-success">{t("pw.sent")}</p>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-3">
            <p className="text-sm text-muted">{t("pw.forgotLead")}</p>
            <div>
              <label htmlFor="email" className="mb-1 block text-sm text-muted">{t("login.email")}</label>
              <input id="email" name="email" type="email" required autoComplete="email"
                className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm focus:border-primary focus:outline-none" />
            </div>
            {error && <p role="alert" className="text-sm text-error">{error}</p>}
            <button disabled={busy} className="btn-primary w-full rounded-xl py-2.5 text-sm font-semibold text-white disabled:opacity-60">{busy ? t("login.wait") : t("pw.send")}</button>
          </form>
        )}
        <Link href="/login" className="mt-5 block text-sm text-primary hover:underline">{t("pw.back")}</Link>
      </main>
    </div>
  );
}
