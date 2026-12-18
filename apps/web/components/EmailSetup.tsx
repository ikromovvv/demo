"use client";

import { useEffect, useRef, useState } from "react";
import { call, getToken, setToken, type Me } from "@/lib/api";
import { emailSetupCode, validSetupEmail } from "@/lib/email-setup";
import { useI18n } from "@/lib/i18n";

type EmailSetupProps = {
  me: Pick<Me, "id" | "email" | "email_verified" | "has_password">;
  onUpdated: (me: Me) => void;
};

const inputStyle = "w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm focus:border-primary";
const buttonStyle = "min-h-10 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50";

export function EmailSetup(props: EmailSetupProps) {
  return <EmailSetupAccount key={props.me.id} {...props} />;
}

function EmailSetupAccount({ me, onUpdated }: EmailSetupProps) {
  const { t, lang } = useI18n();
  const [emailDraft, setEmailDraft] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<"request" | "confirm" | "password">("request");
  const [deadline, setDeadline] = useState(0);
  const [now, setNow] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef<AbortController>(null);
  const codeInput = useRef<HTMLInputElement>(null);
  const passwordInput = useRef<HTMLInputElement>(null);
  const email = me.email || emailDraft;
  const waiting = Math.max(0, Math.ceil((deadline - now) / 1000));
  const complete = me.email_verified && me.has_password;

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (!deadline) return;
    setNow(Date.now());
    const timer = window.setInterval(() => {
      const current = Date.now();
      setNow(current);
      if (current >= deadline) window.clearInterval(timer);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [deadline]);
  useEffect(() => {
    if (step === "confirm") codeInput.current?.focus();
    else if (step === "password") passwordInput.current?.focus();
  }, [step]);

  function pause(seconds: number) {
    const current = Date.now();
    setNow(current);
    setDeadline(current + seconds * 1000);
  }

  async function submit<T>(path: string, body: object, apply: (data: T) => void) {
    const session = getToken();
    if (!session || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError("");
    try {
      const data = await call<T>(path, {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Token ${session}` },
        body: JSON.stringify(body), signal: controller.signal,
      });
      if (!controller.signal.aborted && getToken() === session) apply(data);
    } catch (failure) {
      if (!controller.signal.aborted && getToken() === session) {
        const problem = failure as Error & { code?: string; status?: number; retryAfter?: number };
        setError(problem.message);
        if (problem.status === 429 || problem.code === "email_setup_rate_limited") pause(problem.retryAfter || 60);
        if (problem.code === "code_expired" || problem.code === "code_locked" || problem.code === "email_setup_required") {
          setCode("");
          setStep("request");
        }
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <section id="email-setup" aria-labelledby="email-setup-title" className="card space-y-3 p-5">
      <h2 id="email-setup-title" className="font-semibold">{t("set.email")}</h2>
      {complete ? <p className="text-sm text-muted [overflow-wrap:anywhere]">{me.email}</p> : (
        <div className="space-y-3">
          {step !== "password" && <form className="space-y-2" onSubmit={(event) => {
            event.preventDefault();
            if (!validSetupEmail(email) || waiting) return;
            void submit<{ retry_after: number }>("/auth/email/setup/request", { email: email.trim() }, (data) => {
              setCode("");
              setStep("confirm");
              pause(data.retry_after);
            });
          }}>
            {me.email ? <p className="text-sm text-muted [overflow-wrap:anywhere]">{me.email}</p> : (
              <label className="block space-y-1 text-sm">
                <span>{t("login.email")}</span>
                <input type="email" autoComplete="email" value={emailDraft} maxLength={254} required
                  readOnly={step === "confirm"} disabled={busy} onChange={(event) => setEmailDraft(event.target.value)} className={inputStyle} />
              </label>
            )}
            <div className="flex flex-wrap gap-2">
              <button disabled={busy || waiting > 0 || !validSetupEmail(email)} className={buttonStyle}>
                {t("ve.send")}{waiting > 0 && ` (${new Intl.NumberFormat(lang, { style: "unit", unit: "second", unitDisplay: "narrow" }).format(waiting)})`}
              </button>
              {!me.email && step === "confirm" && <button type="button" disabled={busy} className="min-h-10 px-3 text-sm text-cyan" onClick={() => {
                setStep("request");
                setCode("");
                setError("");
              }}>{t("ap.edit")}</button>}
            </div>
          </form>}
          {step === "confirm" && <form className="space-y-2" onSubmit={(event) => {
            event.preventDefault();
            if (code.length !== 6) return;
            void submit<{ user: Me; password_setup: boolean }>("/auth/email/setup/confirm", { code }, ({ user, password_setup }) => {
              onUpdated(user);
              setCode("");
              setStep(password_setup ? "password" : "request");
            });
          }}>
            <label className="block space-y-1 text-sm">
              <span>{t("2fa.code")}</span>
              <input ref={codeInput} inputMode="numeric" autoComplete="one-time-code" value={code} required
                disabled={busy} onChange={(event) => setCode(emailSetupCode(event.target.value))} className={inputStyle} />
            </label>
            <button disabled={busy || code.length !== 6} className={buttonStyle}>{t("ad.apply")}</button>
          </form>}
          {step === "password" && !me.has_password && <form className="space-y-2" onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const password = new FormData(form).get("password");
            if (typeof password !== "string") return;
            form.reset();
            void submit<{ token: string; user: Me }>("/auth/password/setup", { password }, ({ token, user }) => {
              onUpdated(user);
              setToken(token);
            });
          }}>
            <label className="block space-y-1 text-sm">
              <span>{t("pw.new")}</span>
              <input ref={passwordInput} name="password" type="password" autoComplete="new-password" required minLength={10}
                maxLength={128} disabled={busy} className={inputStyle} />
            </label>
            <button disabled={busy} className={buttonStyle}>{t("pw.save")}</button>
          </form>}
        </div>
      )}
      {me.email_verified && <p role="status" className="text-sm text-success">{t("ve.verified")}</p>}
      {error && <p role="alert" className="text-sm text-error">{error}</p>}
    </section>
  );
}
