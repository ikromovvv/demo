"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { resetPassword } from "@/lib/api";
import { LangSwitch, useT } from "@/lib/i18n";

export default function ResetPasswordPage() {
  const t = useT();
  const [token, setToken] = useState<string | null>(null);
  const [state, setState] = useState<"form" | "done" | "bad">("form");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const tk = new URLSearchParams(window.location.search).get("token");
    setToken(tk);
    if (!tk) setState("bad");
  }, []);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy || !token) return;
    setBusy(true);
    setError(null);
    try {
      await resetPassword(token, String(new FormData(e.currentTarget).get("password")));
      setState("done");
    } catch (err) {
      const code = (err as Error & { code?: string }).code;
      if (code === "bad_token") setState("bad");
      else setError((err as Error).message === "Failed to fetch" ? t("err.api") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative grid min-h-dvh place-items-center px-4">
      <main id="main" className="card-glow w-full max-w-sm p-7">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        <h1 className="mt-6 text-xl font-bold">{t("pw.resetTitle")}</h1>
        {state === "form" && (
          <form onSubmit={submit} className="mt-3 space-y-3">
            <div>
              <label htmlFor="password" className="mb-1 block text-sm text-muted">{t("pw.new")}</label>
              <input id="password" name="password" type="password" required minLength={10} autoComplete="new-password" aria-describedby="pw-rules"
                className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm focus:border-primary focus:outline-none" />
              <p id="pw-rules" className="mt-1.5 text-xs text-muted">{t("login.pwRules")}</p>
            </div>
            {error && <p role="alert" className="text-sm text-error">{error}</p>}
            <button disabled={busy} className="btn-primary w-full rounded-xl py-2.5 text-sm font-semibold text-white disabled:opacity-60">{busy ? t("login.wait") : t("pw.save")}</button>
          </form>
        )}
        {state === "done" && <p role="status" className="mt-3 text-sm text-success">{t("pw.resetDone")}</p>}
        {state === "bad" && <p role="alert" className="mt-3 text-sm text-error">{t("pw.resetBad")}</p>}
        <Link href={state === "bad" ? "/forgot-password" : "/login"} className="mt-5 block text-sm text-primary hover:underline">{state === "bad" ? t("pw.forgotLink") : t("pw.back")}</Link>
      </main>
    </div>
  );
}
