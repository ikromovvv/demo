"use client";

import { useCallback, useEffect, useState } from "react";
import { changePassword, setToken, twoFactorDisable, twoFactorEnable, twoFactorSetup, twoFactorStatus, type TwoFactorStatus } from "@/lib/api";
import { useT } from "@/lib/i18n";

const field = "w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm focus:border-primary focus:outline-none";
const btn = "rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-60";
const msg = (e: unknown) => (e as Error).message;

function PasswordForm() {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    setBusy(true);
    setNote(null);
    try {
      const r = await changePassword(String(f.get("current")), String(f.get("password")));
      setToken(r.token); // the old token ended with the change; this device stays signed in
      form.reset();
      setNote({ ok: true, text: t("pw.changed") });
    } catch (err) {
      setNote({ ok: false, text: msg(err) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className="space-y-2">
      <div>
        <label htmlFor="pw-cur" className="mb-1 block text-sm text-muted">{t("pw.current")}</label>
        <input id="pw-cur" name="current" type="password" required autoComplete="current-password" className={field} />
      </div>
      <div>
        <label htmlFor="pw-new" className="mb-1 block text-sm text-muted">{t("pw.new")}</label>
        <input id="pw-new" name="password" type="password" required minLength={10} autoComplete="new-password" className={field} />
      </div>
      {note && <p role={note.ok ? "status" : "alert"} className={`text-sm ${note.ok ? "text-success" : "text-error"}`}>{note.text}</p>}
      <button disabled={busy} className={btn}>{t("pw.change")}</button>
    </form>
  );
}

function TwoFactor({ st, reload }: { st: TwoFactorStatus; reload: () => void }) {
  const t = useT();
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [disabling, setDisabling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try { await fn(); } catch (err) { setError(msg(err)); } finally { setBusy(false); }
  }

  if (codes) {
    return (
      <div>
        <h3 className="font-medium">{t("2fa.recoveryTitle")}</h3>
        <p className="mb-2 text-sm text-muted">{t("2fa.recoveryLead")}</p>
        <ul className="mb-3 grid grid-cols-2 gap-1 font-mono text-sm">{codes.map((c) => <li key={c} className="rounded bg-bg px-2 py-1">{c}</li>)}</ul>
        <button className={btn} onClick={() => { setCodes(null); reload(); }}>{t("2fa.saved")}</button>
      </div>
    );
  }
  if (setup) {
    return (
      <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); const code = String(new FormData(e.currentTarget).get("code")); run(async () => { setCodes((await twoFactorEnable(code)).recovery_codes); setSetup(null); }); }}>
        <p className="text-sm text-muted">{t("2fa.scan")}</p>
        <p className="text-sm"><span className="text-muted">{t("2fa.secret")}: </span><code className="select-all break-all rounded bg-bg px-2 py-1 font-mono">{setup.secret}</code></p>
        <a href={setup.uri} className="inline-block text-sm text-primary hover:underline">{t("2fa.openApp")}</a>
        <div>
          <label htmlFor="otp-on" className="mb-1 block text-sm text-muted">{t("2fa.code")}</label>
          <input id="otp-on" name="code" required inputMode="numeric" autoComplete="one-time-code" className={field} />
        </div>
        {error && <p role="alert" className="text-sm text-error">{error}</p>}
        <button disabled={busy} className={btn}>{t("2fa.confirm")}</button>
      </form>
    );
  }
  if (st.enabled) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-success">{t("2fa.on", { n: st.recovery_left })}</p>
        {!disabling ? (
          <button className="rounded-lg border border-line px-4 py-2 text-sm hover:border-error" onClick={() => setDisabling(true)}>{t("2fa.disable")}</button>
        ) : (
          <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); run(async () => { await twoFactorDisable(String(f.get("password") ?? ""), String(f.get("code"))); setDisabling(false); reload(); }); }}>
            <p className="text-sm text-muted">{t("2fa.disableLead")}</p>
            {st.has_password && (
              <div>
                <label htmlFor="otp-pw" className="mb-1 block text-sm text-muted">{t("login.password")}</label>
                <input id="otp-pw" name="password" type="password" required autoComplete="current-password" className={field} />
              </div>
            )}
            <div>
              <label htmlFor="otp-off" className="mb-1 block text-sm text-muted">{t("2fa.code")}</label>
              <input id="otp-off" name="code" required autoComplete="one-time-code" className={field} />
            </div>
            {error && <p role="alert" className="text-sm text-error">{error}</p>}
            <button disabled={busy} className={btn}>{t("2fa.disable")}</button>
          </form>
        )}
      </div>
    );
  }
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">{t("2fa.off")}</p>
      {error && <p role="alert" className="text-sm text-error">{error}</p>}
      <button disabled={busy} className={btn} onClick={() => run(async () => setSetup(await twoFactorSetup()))}>{t("2fa.start")}</button>
    </div>
  );
}

export function SecuritySection() {
  const t = useT();
  const [st, setSt] = useState<TwoFactorStatus | null>(null);
  const reload = useCallback(() => { twoFactorStatus().then(setSt).catch(() => {}); }, []);
  useEffect(reload, [reload]);
  if (!st) return null;
  return (
    <section aria-labelledby="sec" className="card space-y-5 p-5">
      <h2 id="sec" className="font-semibold">{t("pw.title")}</h2>
      {st.has_password ? <PasswordForm /> : <p className="text-sm text-muted">{t("pw.noPassword")}</p>}
      <div className="border-t border-line pt-4">
        <h3 className="font-medium">{t("2fa.title")}</h3>
        <p className="mb-3 text-sm text-muted">{t("2fa.lead")}</p>
        <TwoFactor st={st} reload={reload} />
      </div>
    </section>
  );
}
