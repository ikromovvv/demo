"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { LegalLinks } from "@/components/Legal";
import { Logo } from "@/components/Logo";
import { OAuthSignIn } from "@/components/OAuthButtons";
import { FaceitButton, SteamButton } from "@/components/SteamButton";
import { login, register, setToken } from "@/lib/api";
import { LangSwitch, useT } from "@/lib/i18n";

export default function LoginPage() {
  const router = useRouter();
  const t = useT();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [needOtp, setNeedOtp] = useState(false);
  const [next, setNext] = useState("/matches");
  useEffect(() => { // only the consent screen may ask to be returned to: never an address of someone else's choosing
    const n = new URLSearchParams(window.location.search).get("next");
    if (n?.startsWith("/oauth/authorize?")) setNext(n);
  }, []);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return; // Enter held down used to fire the request many times
    const f = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const u = String(f.get("username"));
      const p = String(f.get("password"));
      const otp = String(f.get("otp") ?? "").trim();
      const r = mode === "login" ? await login(u, p, otp || undefined) : await register(u, String(f.get("email")), p);
      setToken(r.token);
      router.push(next);
    } catch (err) {
      const code = (err as Error & { code?: string }).code;
      if (code === "otp_required") { setNeedOtp(true); setError(null); return; }
      setError((err as Error).message === "Failed to fetch" ? t("err.api") : (err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const field = "w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm focus:border-primary focus:outline-none";

  return (
    <div className="relative grid min-h-dvh place-items-center overflow-hidden px-4">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <main id="main" className="card-glow relative w-full max-w-sm p-7">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        <h1 className="mt-6 text-xl font-bold">{mode === "login" ? t("login.title") : t("login.titleRegister")}</h1>
        <div className="mt-5">
          <div className="space-y-2">
            <SteamButton next={next} onError={setError} />
            <FaceitButton next={next} onError={setError} />
            <OAuthSignIn next={next} onError={setError} />
          </div>
          <p className="mt-2 text-center text-xs text-muted">{t("login.steamHint")}</p>
        </div>
        <div className="my-5 flex items-center gap-3 text-xs text-muted" aria-hidden="true">
          <span className="h-px flex-1 bg-line" /> {t("login.or")} <span className="h-px flex-1 bg-line" />
        </div>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <label htmlFor="username" className="mb-1 block text-sm text-muted">{t("login.username")}</label>
            <input id="username" name="username" required autoComplete="username" className={field} />
          </div>
          {mode === "register" && (
            <div>
              <label htmlFor="email" className="mb-1 block text-sm text-muted">{t("login.email")}</label>
              <input id="email" name="email" type="email" required autoComplete="email" className={field} />
            </div>
          )}
          <div>
            <label htmlFor="password" className="mb-1 block text-sm text-muted">{t("login.password")}</label>
            <input id="password" name="password" type="password" required minLength={mode === "register" ? 10 : undefined}
              autoComplete={mode === "login" ? "current-password" : "new-password"} className={field}
              aria-describedby={mode === "register" ? "pw-rules" : undefined} />
            {mode === "register" && (
              <p id="pw-rules" className="mt-1.5 text-xs text-muted">
                {t("login.pwRules")}
              </p>
            )}
          </div>
          {mode === "login" && needOtp && (
            <div>
              <label htmlFor="otp" className="mb-1 block text-sm text-muted">{t("2fa.loginCode")}</label>
              <input id="otp" name="otp" required autoFocus inputMode="numeric" autoComplete="one-time-code" className={field} />
              <p className="mt-1.5 text-xs text-muted">{t("2fa.loginHint")}</p>
            </div>
          )}
          {error && <p role="alert" className="text-sm text-error">{error}</p>}
          <button disabled={busy} className="btn-primary w-full rounded-xl py-2.5 text-sm font-semibold text-white disabled:opacity-60">
            {busy ? t("login.wait") : mode === "login" ? t("login.submit") : t("login.create")}
          </button>
        </form>
        {mode === "login" && <Link href="/forgot-password" className="mt-4 block text-sm text-muted hover:text-ink">{t("pw.forgotLink")}</Link>}
        <button onClick={() => setMode(mode === "login" ? "register" : "login")} className="mt-4 text-sm text-primary hover:underline">
          {mode === "login" ? t("login.toRegister") : t("login.toLogin")}
        </button>
        <p className="mt-6 flex items-start gap-2 border-t border-line pt-4 text-xs text-muted">
          <ShieldCheck size={14} className="mt-0.5 shrink-0 text-success" aria-hidden="true" />
          {t("login.trust")}
        </p>
        <Link href="/" className="mt-3 block text-xs text-muted hover:text-ink">{t("login.back")}</Link>
        <LegalLinks className="mt-4" />
      </main>
    </div>
  );
}
