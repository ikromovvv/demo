"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2, XCircle } from "lucide-react";
import { Logo } from "@/components/Logo";
import { loginExchange, setToken } from "@/lib/api";
import { LangSwitch, useT } from "@/lib/i18n";
import { exchangeFailure, safeCallbackNext } from "@/lib/provider-callback";

type Status = "signing" | "challenge" | "invalid" | "locked" | "expired" | "provider" | "retry" | "restart";
const button = "btn-primary rounded-xl px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-60";

export default function ProviderCallbackPage() {
  const router = useRouter();
  const t = useT();
  const [status, setStatus] = useState<Status>("signing");
  const [needsOtp, setNeedsOtp] = useState(false);
  const [busy, setBusy] = useState(false);
  const mounted = useRef(false);
  const initialized = useRef(false);
  const redeeming = useRef(false);
  const callback = useRef<{ code: string; next: string } | null>(null);

  const redeem = useCallback(async (otp?: string) => {
    const pending = callback.current;
    if (!pending || redeeming.current) return;
    redeeming.current = true;
    setBusy(true);
    try {
      const result = await loginExchange(pending.code, otp);
      callback.current = null;
      if (!mounted.current) return;
      if (typeof result?.token !== "string" || !result.token.trim()) {
        setStatus("restart");
        return;
      }
      setToken(result.token);
      setStatus("signing");
      router.replace(pending.next);
    } catch (error) {
      // A successful response already consumed the code, even if local session setup failed.
      const failure = callback.current ? exchangeFailure(error) : "restart";
      if (failure === "locked" || failure === "expired") callback.current = null;
      if (!mounted.current) return;
      if (failure === "challenge" || failure === "invalid") setNeedsOtp(true);
      setStatus(failure);
    } finally {
      redeeming.current = false;
      if (mounted.current) setBusy(false);
    }
  }, [router]);

  useEffect(() => {
    mounted.current = true;
    if (!initialized.current) {
      initialized.current = true;
      const params = new URLSearchParams(window.location.search);
      // Keep the one-time code only in this component. Strict Mode can replay this effect.
      window.history.replaceState(window.history.state, "", window.location.pathname);
      const code = params.get("code");
      if (params.has("error")) setStatus("provider");
      else if (!code) setStatus("expired");
      else {
        callback.current = { code, next: safeCallbackNext(params.get("next")) };
        void redeem();
      }
    }
    return () => { mounted.current = false; };
  }, [redeem]);

  const showOtp = needsOtp && (status === "challenge" || status === "invalid" || status === "retry");
  const error = status === "invalid" ? t("cb.otpInvalid")
    : status === "locked" ? t("cb.otpLocked")
    : status === "expired" ? t("cb.expired")
    : status === "provider" ? t("cb.providerFailed")
    : status === "retry" ? t("cb.exchangeRetry")
    : status === "restart" ? t("cb.exchangeRestart") : null;

  return (
    <div className="grid min-h-dvh place-items-center px-4">
      <main id="main" className="card-glow w-full max-w-sm p-7">
        <div className="flex items-center justify-between"><Logo /><LangSwitch /></div>
        {showOtp ? (
          <>
            <h1 className="mt-6 text-xl font-bold">{t("cb.verify")}</h1>
            <form className="mt-4 space-y-3" onSubmit={(event) => {
              event.preventDefault();
              const otp = String(new FormData(event.currentTarget).get("otp") ?? "").trim();
              if (otp) void redeem(otp);
            }}>
              <label htmlFor="otp" className="block text-sm text-muted">{t("2fa.loginCode")}</label>
              <input id="otp" name="otp" maxLength={64} required autoFocus autoComplete="one-time-code"
                autoCapitalize="none" spellCheck={false} aria-invalid={status === "invalid"}
                aria-describedby={error ? "otp-hint otp-error" : "otp-hint"}
                className="w-full rounded-xl border border-line bg-bg px-3 py-2.5 text-sm focus:border-primary focus:outline-none" />
              <p id="otp-hint" className="text-xs text-muted">{t("2fa.loginHint")}</p>
              {error && <p id="otp-error" role="alert" className="text-sm text-error">{error}</p>}
              <button disabled={busy} className={`w-full ${button}`}>{busy ? t("cb.signing") : t("login.submit")}</button>
            </form>
            <Link href="/login" className="mt-4 inline-block text-sm text-primary hover:underline">{t("login.title")}</Link>
          </>
        ) : error ? (
          <div className="text-center">
            <XCircle className="mx-auto mt-6 text-error" size={32} aria-hidden="true" />
            <h1 className="mt-3 font-bold">{t("cb.failed")}</h1>
            <p role="alert" className="mt-2 text-sm text-muted">{error}</p>
            {status === "retry" ? <button type="button" disabled={busy} onClick={() => void redeem()}
              className={`mt-6 ${button}`}>{busy ? t("cb.signing") : t("cb.retry")}</button>
              : <Link href="/login" className={`mt-6 inline-block ${button}`}>{t("cb.retry")}</Link>}
          </div>
        ) : (
          <div className="text-center">
            <Loader2 className="mx-auto mt-6 animate-spin text-primary motion-reduce:animate-none" size={32} aria-hidden="true" />
            <p className="mt-3 text-sm text-muted" aria-live="polite">{t("cb.signing")}</p>
          </div>
        )}
      </main>
    </div>
  );
}
