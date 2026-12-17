"use client";

import { useEffect, useState } from "react";
import { createApp, deleteApp, disconnectApp, editApp, listApps, listConnectedApps, rotateAppSecret, type ConnectedApp, type OAuthAppRow } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const input = "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none";
const danger = "rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error";

/** Apps that can read my data, with a way to cut each one off. */
export function ConnectedApps() {
  const { t } = useI18n();
  const [rows, setRows] = useState<ConnectedApp[] | null>(null);
  const load = () => listConnectedApps().then((d) => setRows(d.results)).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!rows) return null;
  return (
    <section id="connected-apps" aria-labelledby="cn" className="card p-5">
      <h2 id="cn" className="font-semibold">{t("cn.title")}</h2>
      {rows.length === 0 ? <p className="mt-1 text-sm text-muted">{t("cn.none")}</p> : (
        <ul className="mt-2 divide-y divide-line">
          {rows.map((a) => (
            <li key={a.app_id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <span className="font-medium">{a.name}</span>
              <span className="text-xs text-muted">{t("cs.by", { name: a.developer })} · {a.scopes.join(", ")}</span>
              <button onClick={() => disconnectApp(a.app_id).then(load)} className={`ml-auto ${danger}`}>{t("cn.disconnect")}</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Manage OAuth applications registered to my account. */
export function DeveloperApps() {
  const { t } = useI18n();
  const [rows, setRows] = useState<OAuthAppRow[] | null>(null);
  const [name, setName] = useState("");
  const [uri, setUri] = useState("");
  const [confidential, setConfidential] = useState(true);
  const [editing, setEditing] = useState<OAuthAppRow | null>(null);
  const [busy, setBusy] = useState(false);
  const [fresh, setFresh] = useState<OAuthAppRow | null>(null);
  const [err, setErr] = useState("");
  const load = () => listApps().then((d) => setRows(d.results)).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!rows) return null;
  const run = async (action: () => Promise<void>) => {
    setErr("");
    setFresh(null);
    setBusy(true);
    try {
      await action();
    } catch (error) {
      setErr(error instanceof Error ? error.message : t("ap.error"));
    } finally {
      setBusy(false);
    }
  };
  const startEdit = (app: OAuthAppRow | null) => {
    setEditing(app);
    setName(app?.name ?? "");
    setUri(app?.redirect_uris.join(" ") ?? "");
    setErr("");
  };
  const save = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const uris = uri.split(/\s+/).filter(Boolean);
      if (editing) {
        const app = await editApp(editing.id, name.trim(), uris);
        setRows(rows.map((row) => row.id === app.id ? app : row));
      } else {
        const { client_secret, ...app } = await createApp(name.trim(), uris, confidential);
        setRows([app, ...rows]);
        if (client_secret) setFresh({ ...app, client_secret });
      }
      startEdit(null);
    });
  };
  return (
    <section id="apps" aria-labelledby="ap" className="card p-5">
      <h2 id="ap" className="font-semibold">{t("ap.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("ap.help")} <a className="text-primary hover:underline" href="/developers#oauth">{t("ak.docs")}</a></p>
      {fresh?.client_secret && (
        <div role="status" className="mt-3 rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">
          <p className="font-semibold">{t("ap.secretNow")}</p>
          <p className="mt-1 break-all font-mono text-xs text-muted">{fresh.client_id}</p>
          <code className="mt-1 block break-all font-mono text-xs">{fresh.client_secret}</code>
          <button onClick={() => setFresh(null)} className="mt-2 text-xs text-primary hover:underline">{t("ak.done")}</button>
        </div>
      )}
      <form onSubmit={save} className="mt-3">
        <fieldset disabled={busy} className="space-y-2">
          {editing && <legend className="text-sm font-semibold">{t("ap.editing", { name: editing.name })}</legend>}
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} aria-label={t("ap.name")} placeholder={t("ap.name")} className={input} />
          <input value={uri} onChange={(e) => setUri(e.target.value)} aria-label={t("ap.uri")} placeholder={t("ap.uri")} className={input} />
          {!editing && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={confidential} onChange={(e) => setConfidential(e.target.checked)} /> {t("ap.confidential")}
            </label>
          )}
          <div className="flex items-center gap-2">
            <button disabled={name.trim().length < 3 || !uri.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t(editing ? "ap.save" : "ap.create")}</button>
            {editing && <button type="button" onClick={() => startEdit(null)} className={danger}>{t("ap.cancel")}</button>}
          </div>
        </fieldset>
      </form>
      {err && <p role="alert" className="mt-2 text-sm text-error">{err}</p>}
      {rows.length > 0 && (
        <ul className="mt-4 divide-y divide-line">
          {rows.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <span className="font-medium">{a.name}</span>
              <code className="break-all text-xs text-muted">{a.client_id}</code>
              {a.disabled && <span className="text-xs text-error">{t("ap.disabled")}</span>}
              <div className="ml-auto flex flex-wrap gap-2">
                <button disabled={busy} onClick={() => { setFresh(null); startEdit(a); }} className={danger}>{t("ap.edit")}</button>
                {a.confidential && !a.disabled && (
                  <button disabled={busy} className={danger} onClick={() => {
                    if (window.confirm(t("ap.confirmRotate"))) {
                      void run(async () => setFresh(await rotateAppSecret(a.id)));
                    }
                  }}>{t("ap.rotate")}</button>
                )}
                <button disabled={busy} className={danger} onClick={() => {
                  if (window.confirm(t("ap.confirmDelete"))) {
                    void run(async () => {
                      await deleteApp(a.id);
                      setRows(rows.filter((row) => row.id !== a.id));
                      if (editing?.id === a.id) startEdit(null);
                    });
                  }
                }}>{t("ap.delete")}</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
