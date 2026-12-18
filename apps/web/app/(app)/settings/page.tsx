"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Bell, CheckCircle2, Copy, Code2, Globe2, Loader2, LogOut, Monitor, ShieldCheck, UserRound } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { RegionalSettings } from "@/components/RegionalSettings";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { InstallApp } from "@/components/InstallApp";
import { ConnectedApps, DeveloperApps } from "@/components/AppsSection";
import { KeyUsage } from "@/components/KeyUsage";
import { OAuthButton, useProviders } from "@/components/OAuthButtons";
import { FaceitHealth, SteamGrant } from "@/components/ProviderHealth";
import { EmailSetup } from "@/components/EmailSetup";
import { SecuritySection } from "@/components/SecuritySection";
import { FaceitButton, SteamButton } from "@/components/SteamButton";
import { disablePush, enablePush, isPushOn, pushConfig, pushSupported } from "@/lib/push";
import { API_URL, deleteAccount, downloadMyData, setToken, getEntitlements, type Meter, approveDevice, createApiKey, createWebhook, deleteWebhook, enableWebhook, listWebhooks, testWebhook, listApiKeys, revokeApiKey, updateMe, getMe, getNotifPrefs, requestEmailVerification, telegramLink, telegramStatus, telegramTest, telegramUnlink, getToken, listDevices, logout, oauthUnlink, providerUnlink, revokeDevice, setNotifPrefs, type DeviceDto, type Me, type NotifKind } from "@/lib/api";
import { DEVICE_FALLBACK_MS, deviceOnline, devicePollDelay, deviceReads, nextDeviceExpiry } from "@/lib/devicePresence";
import { createLiveRefresh, subscribeLive } from "@/lib/live";
import { storageQuota, storageSize, storageUsageRows } from "@/lib/storageUsage";
import { LangSwitch, useI18n } from "@/lib/i18n";

const KINDS: NotifKind[] = ["analysis_done", "highlight", "video_ready", "video_failed", "team_invite", "friend_request", "demo_expiring", "tournament_start", "tournament_end", "appeal_accepted", "appeal_rejected", "pro_ended", "ticket_reply", "new_login"];

const PRIVACY = [
  ["profile_visibility", "priv.profile"], ["stats_visibility", "priv.stats"],
  ["match_visibility", "priv.matches"], ["highlight_visibility", "priv.highlights"],
] as const;

function Privacy() {
  const { t } = useI18n();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { getMe().then(setMe).catch(() => {}); }, []);
  if (!me) return null;
  const set = (patch: Parameters<typeof updateMe>[0]) => { const prev = me; setMe({ ...me, ...patch }); updateMe(patch).then(setMe).catch(() => setMe(prev)); };
  return (
    <section id="privacy" aria-labelledby="prv" className="card p-5">
      <h2 id="prv" className="font-semibold">{t("priv.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("priv.help")}</p>
      <ul className="mt-3 space-y-2">
        {PRIVACY.map(([field, label]) => (
          <li key={field}>
            <label className="flex flex-wrap items-center justify-between gap-3 text-sm">
              <span>{t(label)}</span>
              <select value={me[field] ?? "private"} onChange={(e) => set({ [field]: e.target.value })}
                className="rounded-lg border border-line bg-surface px-2 py-1 text-sm focus:border-primary focus:outline-none">
                <option value="private">{t("priv.lvl.private")}</option>
                <option value="friends">{t("priv.lvl.friends")}</option>
                <option value="public">{t("priv.lvl.public")}</option>
              </select>
            </label>
          </li>
        ))}
        <li>
          <label className="flex cursor-pointer items-center gap-3 text-sm">
            <input type="checkbox" checked={!!me.show_steam_id} className="h-4 w-4 accent-primary" onChange={(e) => set({ show_steam_id: e.target.checked })} />
            {t("priv.steam")}
          </label>
        </li>
      </ul>
      {me.profile_visibility !== "private" && (
        <p className="mt-3 text-sm">{t("priv.link")} <Link className="text-primary hover:underline" href={`/players/${encodeURIComponent(me.username)}`}>/players/{me.username}</Link></p>
      )}
    </section>
  );
}

function Usage() {
  const { t } = useI18n();
  const format = useRegionalFormats();
  const [e, setE] = useState<Awaited<ReturnType<typeof getEntitlements>> | null>(null);
  useEffect(() => {
    const token = getToken();
    if (!token) return;
    const controller = new AbortController();
    getEntitlements(controller.signal).then((value) => {
      if (!controller.signal.aborted && getToken() === token) setE(value);
    }).catch(() => {});
    return () => controller.abort();
  }, []);
  if (!e) return null;
  const storageRows = storageUsageRows(e.storage_by_type);
  const bytes = (n: number) => storageSize(n, format.number);
  const rows: [string, Meter, (n: number) => string][] = [
    [t("us.ai"), e.ai_usd, (n) => format.number(n, { style: "currency", currency: "USD" })],
    [t("us.keys"), e.api_keys, (n) => format.number(n)],
    [t("us.hooks"), e.webhooks, (n) => format.number(n)],
  ];
  if (!storageRows.length) rows.unshift([t("us.storage"), e.storage, bytes]);
  return (
    <section id="usage" aria-labelledby="usg" className="card p-5">
      <h2 id="usg" className="font-semibold">{t("us.title")} <span className="ml-2 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-semibold text-primary">{e.plan === "pro" ? "Pro" : "Free"}</span></h2>
      <p className="mt-1 text-sm text-muted">{t("us.help")}</p>
      {storageRows.length > 0 && (
        <ul className="mt-4 grid gap-2 sm:grid-cols-3" aria-label={t("us.storageTypes")}>
          {storageRows.map(({ category, usage }) => {
            const label = t(`us.storage.${category}`);
            const { size, progress, status } = storageQuota(usage);
            const sizeLabel = size === "total" ? bytes(usage.known_bytes)
              : size === "known" ? t("us.storageKnown", { size: bytes(usage.known_bytes) })
              : t("us.storageUnknown");
            return (
              <li key={category} className="min-w-0 rounded-xl border border-line p-3">
                <p className="text-sm font-semibold">{label}</p>
                <p className="mt-1 text-sm tabular-nums">{sizeLabel}</p>
                <p className="mt-1 text-xs text-muted">{t("us.storageCount", { n: format.number(usage.count) })}</p>
                {category === "replay" && <p className="text-xs text-muted">{t("us.storageReplayHint")}</p>}
                {usage.unknown_count > 0 && (
                  <p className="text-xs text-muted">{t("us.storageMissing", { n: format.number(usage.unknown_count) })}</p>
                )}
                <p className="mt-2 text-xs text-muted">{usage.limit_bytes === null
                  ? t("us.storageNoLimit")
                  : t("us.storageLimit", { size: bytes(usage.limit_bytes) })}</p>
                {progress && (
                  <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-elevated" role="progressbar" aria-label={label}
                    aria-valuemin={0} aria-valuemax={progress.limit} aria-valuenow={progress.used}
                    aria-valuetext={`${sizeLabel} / ${bytes(progress.limit)}`}>
                    <div className={`h-full ${status === "full" ? "bg-error" : status === "warn" ? "bg-warning" : "bg-primary"}`}
                      style={{ width: `${progress.percent}%` }} />
                  </div>
                )}
                {status && (
                  <p className={`mt-1 text-xs ${status === "full" ? "text-error" : "text-warning"}`}>
                    {t(status === "full" ? "us.full" : "us.storageWarn")}
                  </p>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <ul className="mt-3 space-y-3">
        {rows.map(([label, m, fmt]) => (
          <li key={label}>
            <div className="flex justify-between text-sm"><span>{label}</span><span className={m.full ? "text-error" : m.warn ? "text-warning" : "text-muted"}>{fmt(m.used)} / {fmt(m.limit)}</span></div>
            <div className="mt-1 h-2 overflow-hidden rounded-full bg-elevated" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={m.limit} aria-valuenow={Math.min(m.used, m.limit)}>
              <div className={`h-full ${m.full ? "bg-error" : m.warn ? "bg-warning" : "bg-primary"}`} style={{ width: `${Math.min(100, m.limit ? (100 * m.used) / m.limit : 0)}%` }} />
            </div>
            {m.full && <p className="mt-1 text-xs text-error">{t("us.full")}</p>}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">{t("us.credits", { n: e.credits })} · {t("us.noBilling")}</p>
    </section>
  );
}

function YourData() {
  const { t } = useI18n();
  const [me, setMe] = useState<Me | null>(null);
  const [typed, setTyped] = useState("");
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { getMe().then(setMe).catch(() => {}); }, []);
  if (!me) return null;
  const del = (e: React.FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    const session = getToken();
    if (!session) return;
    deleteAccount(typed.trim(), pw)
      .then(() => { if (getToken() !== session) return; setToken(null); window.location.href = "/"; })
      .catch((x) => { setErr(x.message); setBusy(false); });
  };
  return (
    <section id="your-data" aria-labelledby="yd" className="card p-5">
      <h2 id="yd" className="font-semibold">{t("yd.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("yd.exportHelp")}</p>
      <button onClick={() => downloadMyData().catch((x) => setErr(x.message))} className="mt-3 rounded-lg border border-line px-4 py-2 text-sm hover:border-primary">{t("yd.export")}</button>
      <details className="mt-5 rounded-xl border border-error/40 p-4">
        <summary className="cursor-pointer text-sm font-semibold text-error">{t("yd.delete")}</summary>
        <p className="mt-2 text-sm text-muted">{t("yd.deleteHelp")}</p>
        <form onSubmit={del} className="mt-3 space-y-2">
          <input value={typed} onChange={(e) => setTyped(e.target.value)} aria-label={t("yd.typeName", { n: me.username })} placeholder={t("yd.typeName", { n: me.username })}
            className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-error focus:outline-none" />
          {me.has_password && (
            <input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" aria-label={t("yd.password")} placeholder={t("yd.password")}
              className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-error focus:outline-none" />
          )}
          <button disabled={busy || typed.trim().toLowerCase() !== me.username.toLowerCase()} className="rounded-lg bg-error px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("yd.confirm")}</button>
        </form>
      </details>
      {err && <p role="alert" className="mt-3 text-sm text-error">{err}</p>}
    </section>
  );
}

function ApiKeys() {
  const { t } = useI18n();
  const [d, setD] = useState<Awaited<ReturnType<typeof listApiKeys>> | null>(null);
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string[]>(["stats:read"]);
  const [open, setOpen] = useState<number | null>(null);
  const [secret, setSecret] = useState("");
  const [err, setErr] = useState("");
  const load = () => listApiKeys().then(setD).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const apiBase = new URL(API_URL, window.location.origin).href;
  const create = (e: React.FormEvent) => {
    e.preventDefault(); setErr("");
    createApiKey(name.trim(), picked).then((k) => { setSecret(k.secret); setName(""); load(); }).catch((x) => setErr(x.message));
  };
  return (
    <section id="api-keys" aria-labelledby="apk" className="card p-5">
      <h2 id="apk" className="font-semibold">{t("ak.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("ak.help")}</p>
      {secret && (
        <div role="status" className="mt-3 rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">
          <p className="font-semibold">{t("ak.copyNow")}</p>
          <code className="mt-1 block break-all font-mono text-xs">{secret}</code>
          <button onClick={() => setSecret("")} className="mt-2 text-xs text-primary hover:underline">{t("ak.done")}</button>
        </div>
      )}
      <form onSubmit={create} className="mt-3 space-y-2">
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} aria-label={t("ak.name")} placeholder={t("ak.name")}
          className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none" />
        <div className="flex flex-wrap gap-4 text-sm">
          {d.scopes.map((s) => (
            <label key={s} className="flex items-center gap-2">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={picked.includes(s)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, s] : picked.filter((x) => x !== s))} />
              <code className="text-xs">{s}</code>
            </label>
          ))}
        </div>
        <button disabled={!name.trim() || !picked.length} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("ak.create")}</button>
        {err && <p role="alert" className="text-sm text-error">{err}</p>}
      </form>
      {d.results.length > 0 && (
        <ul className="mt-4 divide-y divide-line">
          {d.results.map((k) => (
            <li key={k.id} className={`flex flex-wrap items-center gap-3 py-2.5 text-sm ${k.revoked ? "opacity-50" : ""}`}>
              <span className="font-medium">{k.name}</span>
              <code className="text-xs text-muted">{k.prefix}…</code>
              <span className="text-xs text-muted">{k.scopes.join(", ")}</span>
              <span className="ml-auto text-xs text-muted">{k.revoked ? t("ak.revoked") : k.suspended ? t("ak.planSuspended") : t("ak.used", { n: k.use_count })}</span>
              <button aria-expanded={open === k.id} onClick={() => setOpen(open === k.id ? null : k.id)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">{t("ak.stats")}</button>
              {!k.revoked && <button onClick={() => revokeApiKey(k.id).then(load)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("ak.revoke")}</button>}
              {open === k.id && <div className="w-full"><KeyUsage id={k.id} /></div>}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">{t("ak.usage")} <code>curl -H "Authorization: Bearer dl_…" {apiBase}/dev/stats</code> <a className="text-primary hover:underline" href={`${API_URL}/dev/openapi.json`} target="_blank" rel="noreferrer">OpenAPI</a> · {t("ak.sdk")} · <a className="text-primary hover:underline" href="/developers">{t("ak.docs")}</a></p>
    </section>
  );
}

function Webhooks() {
  const { t } = useI18n();
  const [d, setD] = useState<Awaited<ReturnType<typeof listWebhooks>> | null>(null);
  const [url, setUrl] = useState("");
  const [picked, setPicked] = useState<string[]>(["match.analyzed"]);
  const [secret, setSecret] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const load = () => listWebhooks().then(setD).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!d) return null;
  const fail = (e: Error) => setMsg({ ok: false, text: e.message });
  return (
    <section id="webhooks" aria-labelledby="whk" className="card p-5">
      <h2 id="whk" className="font-semibold">{t("wh.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("wh.help")}</p>
      {secret && (
        <div role="status" className="mt-3 rounded-xl border border-warning/40 bg-warning/10 p-3 text-sm">
          <p className="font-semibold">{t("wh.copyNow")}</p>
          <code className="mt-1 block break-all font-mono text-xs">{secret}</code>
          <button onClick={() => setSecret("")} className="mt-2 text-xs text-primary hover:underline">{t("ak.done")}</button>
        </div>
      )}
      <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); setMsg(null); createWebhook(url.trim(), picked).then((h) => { setSecret(h.secret); setUrl(""); load(); }).catch(fail); }}>
        <input value={url} onChange={(e) => setUrl(e.target.value)} type="url" maxLength={300} aria-label="URL" placeholder="https://example.com/demolens-hook"
          className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none" />
        <div className="flex flex-wrap gap-4 text-sm">
          {d.events.map((ev) => (
            <label key={ev} className="flex items-center gap-2">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={picked.includes(ev)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, ev] : picked.filter((x) => x !== ev))} />
              <code className="text-xs">{ev}</code>
            </label>
          ))}
        </div>
        <button disabled={!url.trim() || !picked.length} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("wh.create")}</button>
      </form>
      {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.text}</p>}
      {d.results.length > 0 && (
        <ul className="mt-4 divide-y divide-line">
          {d.results.map((h) => (
            <li key={h.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
              <span className="min-w-0 flex-1 break-all">{h.url}<span className="block text-xs text-muted">{h.events.join(", ")}</span></span>
              {(h.suspended || !h.active) && <span className="text-xs text-error">{h.suspended ? t("ak.planSuspended") : t("wh.off")}</span>}
              {!h.suspended && !h.active && <button onClick={() => enableWebhook(h.id).then(load)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">{t("wh.enable")}</button>}
              <button disabled={h.suspended} onClick={() => testWebhook(h.id).then((r) => { setMsg({ ok: r.ok, text: r.ok ? t("wh.testOk", { c: r.status_code ?? 0 }) : t("wh.testFail", { e: r.error }) }); load(); }).catch(fail)}
                className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">{t("wh.test")}</button>
              <button onClick={() => deleteWebhook(h.id).then(load)} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-error hover:text-error">{t("ak.revoke")}</button>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-muted">{t("wh.verify")}</p>
    </section>
  );
}

function Devices() {
  const format = useRegionalFormats();
  const { t } = useI18n();
  const [list, setList] = useState<DeviceDto[]>([]);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [clock, setClock] = useState(() => Date.now());
  const live = useRef<{ reads: ReturnType<typeof deviceReads>; wake: () => void } | null>(null);

  useEffect(() => {
    const token = getToken();
    if (!token) return;
    const reads = deviceReads(token, getToken);
    let connected = false;
    const updates = createLiveRefresh({
      visible: () => !document.hidden && navigator.onLine && reads.current(),
      fallbackMs: DEVICE_FALLBACK_MS,
      liveMs: DEVICE_FALLBACK_MS,
      async refresh(signal) {
        const currentRead = reads.capture();
        const result = await listDevices(signal);
        const now = Date.now();
        if (!signal.aborted && currentRead()) {
          setList(result.results);
          setClock(now);
        }
        return devicePollDelay(result.results, now, connected);
      },
    });
    const wake = () => {
      if (!document.hidden) setClock(Date.now());
      updates.wake();
    };
    live.current = { reads, wake };
    const unsubscribe = subscribeLive((event) => {
      if (event === "ready" || event === "disconnected") connected = event === "ready";
      updates.onLive(event, "devices");
    });
    wake();
    document.addEventListener("visibilitychange", wake);
    window.addEventListener("online", wake);
    return () => {
      reads.close();
      live.current = null;
      updates.close();
      unsubscribe();
      document.removeEventListener("visibilitychange", wake);
      window.removeEventListener("online", wake);
    };
  }, []);

  useEffect(() => {
    const now = Date.now();
    const expiry = nextDeviceExpiry(list, clock);
    if (expiry === null) return;
    const timer = window.setTimeout(() => setClock(Date.now()), Math.max(0, expiry - now));
    return () => window.clearTimeout(timer);
  }, [list, clock]);

  async function removeDevice(device: DeviceDto) {
    const scope = live.current;
    if (!scope?.reads.current() || !window.confirm(t("dev.confirm", { name: device.name }))) return;
    try {
      await revokeDevice(device.id);
      if (!scope.reads.current()) return;
      scope.reads.invalidate();
      setList((previous) => previous.filter((item) => item.id !== device.id));
      scope.wake();
    } catch (error) {
      if (scope.reads.current()) {
        setMsg({ ok: false, text: (error as Error).message });
        scope.wake();
      }
    }
  }
  return (
    <section id="devices" aria-labelledby="dev" className="card p-5">
      <h2 id="dev" className="font-semibold">{t("dev.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("dev.help")}</p>
      <form className="mt-3 flex gap-2" onSubmit={async (e) => {
        e.preventDefault();
        const scope = live.current;
        if (!scope?.reads.current()) return;
        try {
          const result = await approveDevice(code);
          if (!scope.reads.current()) return;
          setMsg({ ok: true, text: t("dev.approved", { name: result.name }) });
          setCode("");
          scope.reads.invalidate();
          scope.wake();
        } catch (error) {
          if (scope.reads.current()) setMsg({ ok: false, text: (error as Error).message });
        }
      }}>
        <label className="sr-only" htmlFor="dcode">{t("dev.code")}</label>
        <input id="dcode" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="ABCD-EFGH" maxLength={9} autoComplete="off"
          className="w-40 rounded-lg border border-line bg-surface px-3 py-2 font-mono text-sm tracking-widest focus:border-primary focus:outline-none" />
        <button disabled={code.replace(/\W/g, "").length < 8} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("dev.approve")}</button>
      </form>
      {msg && <p role="status" className={`mt-2 text-sm ${msg.ok ? "text-success" : "text-error"}`}>{msg.text}</p>}
      <ul className="mt-4 divide-y divide-line">
        {list.map((d) => {
          const online = deviceOnline(d.last_seen, clock);
          return (
            <li key={d.id} className="flex items-center gap-3 py-2.5 text-sm">
              <span aria-hidden="true" className={`h-2 w-2 rounded-full ${online ? "bg-success" : "bg-muted/50"}`} />
              <span className="flex-1">
                {d.name} <span className="text-muted">· {d.os || "?"} · v{d.version || "?"}</span>
                <span className="block text-[11px] text-muted">
                  {online ? t("dev.online") : d.last_seen ? t("dev.seen", { t: format.date(d.last_seen) }) : t("dev.never")}
                  {d.health?.state ? ` · ${d.health.state}` : ""}{typeof d.health?.cpu === "number" ? ` · CPU ${Math.round(d.health.cpu)}%` : ""}
                </span>
              </span>
              <button onClick={() => void removeDevice(d)}
                className="rounded-lg border border-line px-3 py-1 text-xs hover:border-error hover:text-error">{t("dev.remove")}</button>
            </li>
          );
        })}
        {!list.length && <li className="py-3 text-sm text-muted">{t("dev.none")}</li>}
      </ul>
    </section>
  );
}

function PushDevice() {
  const { t } = useI18n();
  const [cfg, setCfg] = useState<{ enabled: boolean; public_key: string } | null>(null);
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => { pushConfig().then(setCfg).catch(() => {}); isPushOn().then(setOn).catch(() => {}); }, []);
  if (!cfg || !cfg.enabled || !pushSupported()) return null;
  const toggle = async () => {
    setBusy(true); setMsg("");
    try {
      if (on) { await disablePush(); setOn(false); } else { await enablePush(cfg.public_key); setOn(true); }
    } catch (e) {
      setMsg((e as { code?: string }).code === "denied" ? t("push.denied") : (e as Error).message);
    } finally { setBusy(false); }
  };
  return (
    <div className="mt-3 rounded-xl border border-line p-3 text-sm">
      <div className="flex items-start justify-between gap-3">
        <span>{t("push.title")}<span className="block text-xs text-muted">{t("push.help")}</span></span>
        <button type="button" onClick={toggle} disabled={busy} aria-pressed={on}
          className={`shrink-0 rounded-lg px-3 py-1.5 text-xs font-semibold ${on ? "border border-line" : "bg-primary text-white"} disabled:opacity-50`}>{on ? t("push.off") : t("push.on")}</button>
      </div>
      {msg && <p role="alert" className="mt-2 text-xs text-error">{msg}</p>}
    </div>
  );
}

function TelegramConnect() {
  const { t, lang } = useI18n();
  const uz = lang === "uz";
  const [st, setSt] = useState<{ enabled: boolean; linked: boolean } | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [msg, setMsg] = useState("");
  const [link, setLink] = useState("");
  const [sending, setSending] = useState(false);
  const [testSent, setTestSent] = useState(false);
  useEffect(() => { telegramStatus().then(setSt).catch(() => {}); }, []);
  // After the link is opened, check every 3 s for up to 2 minutes whether the bot saw the Start press.
  useEffect(() => {
    if (!waiting) return;
    let n = 0;
    const h = setInterval(() => {
      n += 1;
      telegramStatus().then((s) => { if (s.linked) { setSt(s); setWaiting(false); } }).catch(() => {});
      if (n >= 40) setWaiting(false);
    }, 3000);
    return () => clearInterval(h);
  }, [waiting]);
  if (!st || !st.enabled) return null;
  const connect = () => {
    setMsg("");
    telegramLink().then((r) => setLink(r.url)).catch((e: Error) => setMsg(e.message));
  };
  const disconnect = () => { telegramUnlink().then(() => { setSt({ ...st, linked: false }); setLink(""); setTestSent(false); }).catch((e: Error) => setMsg(e.message)); };
  async function sendTest() {
    const token = getToken();
    setSending(true); setTestSent(false); setMsg("");
    try {
      const result = await telegramTest();
      if (token === getToken()) setTestSent(result.sent);
    } catch (error) {
      if (token === getToken()) setMsg((error as Error).message);
    } finally {
      if (token === getToken()) setSending(false);
    }
  }
  return (
    <div className="mt-3 rounded-xl border border-line p-3 text-sm">
      <div className="flex items-start justify-between gap-3">
        <span>{t("tg.title")}<span className="block text-xs text-muted">{st.linked ? t("tg.linked") : waiting ? t("tg.waiting") : t("tg.help")}</span></span>
        {st.linked
          ? <button type="button" onClick={disconnect} className="shrink-0 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold">{t("tg.disconnect")}</button>
          : <button type="button" onClick={connect} disabled={waiting} className="shrink-0 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50">{t("tg.connect")}</button>}
      </div>
      {!st.linked && link && <a href={link} target="_blank" rel="noopener noreferrer" onClick={() => setWaiting(true)}
        className="mt-3 inline-flex min-h-10 items-center rounded-lg border border-line px-3 text-sm text-primary">
        {uz ? "Telegramda ochish va Start bosish" : "Open Telegram and press Start"}
      </a>}
      {st.linked && <button type="button" disabled={sending} onClick={sendTest}
        className="mt-3 min-h-10 rounded-lg border border-line px-3 text-primary disabled:opacity-60">
        {uz ? "Sinov xabarini yuborish" : "Send a test message"}
      </button>}
      {testSent && <p role="status" className="mt-2 text-xs text-success">{uz ? "Telegram xabarni qabul qildi." : "Telegram accepted the message."}</p>}
      {msg && <p role="alert" className="mt-2 text-xs text-error">{msg}</p>}
    </div>
  );
}

function LinkedProviders({ me, setMe, setMsg }: { me: Me | null; setMe: (m: Me) => void; setMsg: (m: string) => void }) {
  const { t } = useI18n();
  const configured = useProviders();
  const linked = me?.oauth ?? {};
  const shown = (["google", "discord"] as const).filter((p) => configured[p] || linked[p]);
  if (shown.length === 0) return null;
  return (
    <section aria-labelledby="oa" className="card p-5">
      <h2 id="oa" className="font-semibold">{t("oa.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("oa.text")}</p>
      <ul className="mt-4 space-y-3">
        {shown.map((p) => (
          <li key={p} className="flex flex-wrap items-center gap-3">
            {linked[p] !== undefined ? (
              <>
                <span className="inline-flex items-center gap-2 rounded-xl bg-success/10 px-3 py-2 text-sm text-success ring-1 ring-success/30">
                  <CheckCircle2 size={16} aria-hidden="true" /> {p === "google" ? "Google" : "Discord"} · <span className="font-semibold">{linked[p] || t("set.linked")}</span>
                </span>
                <button onClick={() => oauthUnlink(p).then(setMe).catch((e: Error) => setMsg(e.message))} className="ml-auto rounded-lg border border-line px-3 py-1.5 text-sm hover:border-error hover:text-error">{t("set.unlink")}</button>
              </>
            ) : (
              <div className="w-full max-w-xs"><OAuthButton provider={p} link next="/settings" onError={setMsg} /></div>
            )}
          </li>))}
      </ul>
    </section>
  );
}

function InstallSection() {
  const { t } = useI18n();
  return (
    <section aria-labelledby="pwa" className="card p-5">
      <h2 id="pwa" className="font-semibold">{t("pwa.title")}</h2>
      <p className="mb-3 text-sm text-muted">{t("pwa.lead")}</p>
      <InstallApp />
    </section>
  );
}

function NotificationPrefs() {
  const { t } = useI18n();
  const [mailOn, setMailOn] = useState<boolean | null>(null);
  const [mail, setMail] = useState<{ has: boolean; verified: boolean }>({ has: false, verified: false });
  const [mailMsg, setMailMsg] = useState("");
  const [digestOn, setDigestOn] = useState(false);
  useEffect(() => { getMe().then((m) => { setMailOn(!!m.email_notifications); setDigestOn(!!m.weekly_digest); setMail({ has: !!m.email, verified: !!m.email_verified }); }).catch(() => {}); }, []);
  const [kinds, setKinds] = useState<Record<NotifKind, boolean> | null>(null);
  useEffect(() => { getNotifPrefs().then((r) => setKinds(r.kinds)).catch(() => {}); }, []);
  if (!kinds) return null;
  return (
    <section id="notifications" aria-labelledby="ntf" className="card p-5">
      <h2 id="ntf" className="font-semibold">{t("notif.title")}</h2>
      {mailOn !== null && (
        <label className="mt-3 flex cursor-pointer items-start gap-3 rounded-xl border border-line p-3 text-sm">
          <input type="checkbox" checked={mailOn} disabled={!mail.verified} className="mt-0.5 h-4 w-4 accent-primary"
            onChange={(e) => { const on = e.target.checked; setMailOn(on); updateMe({ email_notifications: on }).catch(() => setMailOn(!on)); }} />
          <span>{t("notif.email")}<span className="block text-xs text-muted">{t("notif.emailHelp")}</span></span>
        </label>
      )}
      {mailOn !== null && (
        <label className="mt-3 flex cursor-pointer items-start gap-3 rounded-xl border border-line p-3 text-sm">
          <input type="checkbox" checked={digestOn} disabled={!mail.verified} className="mt-0.5 h-4 w-4 accent-primary"
            onChange={(e) => { const on = e.target.checked; setDigestOn(on); updateMe({ weekly_digest: on }).catch(() => setDigestOn(!on)); }} />
          <span>{t("notif.digest")}<span className="block text-xs text-muted">{t("notif.digestHelp")}</span></span>
        </label>
      )}
      <PushDevice />
      <TelegramConnect />
      {mailOn !== null && !mail.verified && (
        <div className="mt-2 text-sm">
          {!mail.has ? <p className="text-muted">{t("ve.noEmail")}</p> : (
            <>
              <p className="text-muted">{t("ve.need")}</p>
              <button type="button" onClick={() => { setMailMsg(""); requestEmailVerification().then(() => setMailMsg(t("ve.sent"))).catch((e: Error) => setMailMsg(e.message)); }}
                className="mt-2 rounded-lg border border-line px-3 py-1.5 text-xs font-semibold hover:border-primary">{t("ve.send")}</button>
              {mailMsg && <p role="status" className="mt-1 text-xs text-muted">{mailMsg}</p>}
            </>
          )}
        </div>
      )}
      <ul className="mt-3 space-y-2">
        {KINDS.map((k) => (
          <li key={k}>
            <label className="flex cursor-pointer items-center gap-3 text-sm">
              <input type="checkbox" checked={kinds[k]} className="h-4 w-4 accent-primary"
                onChange={(e) => { const on = e.target.checked; setKinds({ ...kinds, [k]: on }); setNotifPrefs({ [k]: on }).then((r) => setKinds(r.kinds)).catch(() => setKinds(kinds)); }} />
              {t(`notif.k.${k}` as never)}
            </label>
          </li>
        ))}
      </ul>
    </section>
  );
}

const panels = [
  ["account", "set.account", UserRound, ["steam","faceit","auth","acc","oa","usg"]],
  ["security", "pw.title", ShieldCheck, ["sec","privacy","prv","yd"]],
  ["notifications", "notif.title", Bell, ["ntf"]],
  ["devices", "dev.title", Monitor, ["dev","pwa"]],
  ["language", "set.language", Globe2, ["lng","region"]],
  ["developer", "ak.title", Code2, ["api-keys","apk","apps","whk","webhooks"]],
] as const;

function panelForHash() {
  const hash = location.hash.slice(1);
  return panels.find(([id,,,anchors]) => id === hash || anchors.some(a => a === hash))?.[0] ?? "account";
}

export default function SettingsPage() {
  const { sessionEpoch } = useAccount();
  return <AccountSettings key={sessionEpoch} sessionEpoch={sessionEpoch} />;
}

function AccountSettings({sessionEpoch}: {sessionEpoch: number}) {
  const router = useRouter();
  const { t, lang } = useI18n();
  const uz = lang === "uz";
  const [me, setMe] = useState<Me | null>(null);
  const [securityVisited, setSecurityVisited] = useState(false);
  const [panel, setPanel] = useState<(typeof panels)[number][0]>("account");
  const [state, setState] = useState<"loading" | "ready" | "signin" | "expired" | "failed">("loading");
  const [retry, setRetry] = useState(0);
  const [msg, setMsg] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const select = () => { const next = panelForHash(); setPanel(next); if (next === "security") setSecurityVisited(true); setMsg(null); };
    select();
    window.addEventListener("hashchange",select);
    return () => window.removeEventListener("hashchange",select);
  }, []);
  useEffect(() => {
    const token = getToken();
    if (!token) { setState("signin"); return; }
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    setState("loading");
    getMe().then(profile => {
      if (active && getToken() === token) { setMe(profile); setState("ready"); }
    }).catch(error => {
      if (!active || getToken() !== token) return;
      setState(error?.status === 401 ? "expired" : "failed");
      if (error?.status === 429) timer = setTimeout(() => setRetry(v => v+1), Math.max(1,error.retryAfter || 60)*1000);
    });
    return () => { active = false; clearTimeout(timer); };
  }, [retry]);
  useEffect(() => {
    if (!me || !location.hash) return;
    document.getElementById(location.hash.slice(1))?.scrollIntoView({block:"nearest"});
  }, [panel, me]);

  if (!me) return <div className="card mx-auto grid max-w-md justify-items-center gap-4 p-8 text-center" role="status">
    {state === "loading" ? <><Loader2 className="animate-spin text-cyan"/>{t("set.account")}</> :
      state === "failed" ? <><p>{uz ? "Profilni yuklab bo‘lmadi." : "Could not load your profile."}</p>
        <button className="btn-primary rounded-lg px-5 py-2" onClick={() => setRetry(v => v+1)}>{t("ml.retry")}</button></> :
      <><p>{state === "expired" ? (uz ? "Sessiya tugadi. Qayta kiring." : "Your session expired. Sign in again.") : t("set.needLogin")}</p>
        <Link href="/login?next=/settings" className="btn-primary rounded-lg px-5 py-2 text-white">{t("shell.signIn")}</Link></>}
  </div>;

  const name = me.faceit_nickname || me.username;
  return <div className="mx-auto max-w-5xl space-y-5">
    <h1 className="text-2xl font-bold">{t("set.title")}</h1>
    <header className="relative isolate flex flex-wrap items-center gap-4 overflow-hidden rounded-2xl border border-line bg-gradient-to-r from-[#232044] via-[#161d34] to-[#102930] p-5 sm:p-7">
      <div className="grid size-16 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-cyan to-indigo-500 text-xl font-bold text-bg">{name.slice(0,2).toUpperCase()}</div>
      <div className="min-w-0 flex-1">
        <h2 id="acc" className="truncate text-xl font-bold">{name}</h2>
        <button type="button" title={uz ? "ID nusxasini olish" : "Copy ID"} className="flex items-center gap-2 py-1 text-sm text-muted hover:text-cyan"
          onClick={async () => { try { await navigator.clipboard.writeText(String(me.id)); setCopied(true); } catch { setMsg("ID " + me.id); } }}>
          ID {me.id} {copied ? <CheckCircle2 size={14} className="text-success"/> : <Copy size={14}/>}
        </button>
      </div>
      <div className="flex w-full items-center gap-6 border-t border-white/10 pt-3 text-sm sm:w-auto sm:border-0 sm:pt-0"><div><p className="text-muted">{t("set.plan")}</p><strong className="capitalize">{me.role === "user" ? t("shell.free") : me.role}</strong></div>
      <div><p className="text-muted">{uz ? "Kreditlar" : "Credits"}</p><strong className="tabular-nums text-cyan">{me.credits}</strong></div></div>
    </header>
    <div className="grid items-start gap-5 lg:grid-cols-[234px_minmax(0,1fr)]">
      <nav aria-label={t("set.title")} className="grid grid-cols-2 gap-1 rounded-xl border border-line bg-surface p-2 sm:grid-cols-3 lg:sticky lg:top-20 lg:grid-cols-1">
        {panels.map(([id,label,Icon]) => <a key={id} href={"#"+id} aria-current={id===panel?"page":undefined}
          className={`flex min-h-11 shrink-0 items-center gap-3 rounded-lg px-3 text-sm font-medium ${id===panel?"bg-primary/20 text-white ring-1 ring-inset ring-primary/40":"text-muted hover:bg-elevated hover:text-ink"}`}>
          <Icon size={17} className={id===panel?"text-cyan":""}/>{t(label)}</a>)}
        <button onClick={async () => { await logout().catch(() => {}); if (!getToken()) router.push("/login"); }}
          className="flex min-h-11 shrink-0 items-center gap-3 rounded-lg px-3 text-sm text-muted hover:text-error"><LogOut size={17}/>{t("set.signOut")}</button>
      </nav>
      <div className="min-w-0 space-y-4">
        {msg && <p role="alert" className="rounded-xl bg-error/10 p-4 text-sm text-error">{msg}</p>}
        {panel === "account" && <>
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm"><h2 className="font-semibold">{uz ? "Integratsiyalar" : "Integrations"}</h2><span className="max-w-full truncate text-muted">{me.username} · {me.email || "—"}</span></div>
      <section aria-labelledby="faceit" className="card p-5">
        <h2 id="faceit" className="font-semibold">{t("set.faceit")}</h2>
        {!me.faceit_id && <p className="mt-1 text-sm text-muted">{t("set.faceitText")}</p>}
        {me?.faceit_id ? (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-2 rounded-xl bg-success/10 px-3 py-2 text-sm text-success ring-1 ring-success/30">
              <CheckCircle2 size={16} aria-hidden="true" /> {t("set.linked")} · <span className="font-semibold">{me.faceit_nickname}</span>
            </span>
            {me.faceit_nickname && (
              <a href={`https://www.faceit.com/en/players/${encodeURIComponent(me.faceit_nickname)}`} target="_blank" rel="noreferrer" className="text-sm text-primary hover:underline">
                {t("set.faceitProfile")}
              </a>
            )}
            <button
              onClick={() => providerUnlink("faceit").then(setMe).catch((e: Error) => setMsg(e.message))}
              className="ml-auto rounded-lg border border-line px-3 py-1.5 text-sm hover:border-error hover:text-error"
            >
              {t("set.unlink")}
            </button>
          </div>
        ) : (
          <div className="mt-4 max-w-xs">
            <FaceitButton label={t("set.faceitLink")} next="/settings" onError={setMsg} />
          </div>
        )}
        {me.faceit_id && <FaceitHealth key={me.faceit_id}/>}
      </section>

      <section aria-labelledby="steam" className="card p-5">
        <h2 id="steam" className="font-semibold">{t("set.steam")}</h2>
        <p className="mt-1 text-sm text-muted">
          {!me.steam_id && t("set.steamText")}
        </p>
        {me?.steam_id ? (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-2 rounded-xl bg-success/10 px-3 py-2 text-sm text-success ring-1 ring-success/30">
              <CheckCircle2 size={16} aria-hidden="true" /> {t("set.linked")} · <span className="font-mono">{me.steam_id}</span>
            </span>
            <a href={`https://steamcommunity.com/profiles/${me.steam_id}`} target="_blank" rel="noreferrer" className="text-sm text-primary hover:underline">
              {t("set.profile")}
            </a>
            <button
              onClick={() => providerUnlink("steam").then(setMe).catch((e: Error) => setMsg(e.message))}
              className="ml-auto rounded-lg border border-line px-3 py-1.5 text-sm hover:border-error hover:text-error"
            >
              {t("set.unlink")}
            </button>
          </div>
        ) : (
          <div className="mt-4 max-w-xs">
            <SteamButton label={t("set.link")} next="/settings" onError={setMsg} />
          </div>
        )}
        {me.steam_id && <SteamGrant key={me.steam_id}/>}
        <p className="mt-4 flex items-start gap-2 text-xs text-muted">
          <ShieldCheck size={14} className="mt-0.5 shrink-0 text-success" aria-hidden="true" />
          {t("set.privacy")}
        </p>
      </section>

        <LinkedProviders me={me} setMe={setMe} setMsg={setMsg} />
        <Usage />
        </>}
        {securityVisited && <div hidden={panel !== "security"} className="space-y-4"><Privacy /><EmailSetup me={me} onUpdated={setMe}/><SecuritySection /><YourData /></div>}
        {panel === "notifications" && <NotificationPrefs />}
        {panel === "devices" && <><Devices /><InstallSection /></>}
        {panel === "developer" && <><ApiKeys /><DeveloperApps /><ConnectedApps /><Webhooks /></>}
        {panel === "language" && <>
      <section aria-labelledby="lng" className="card p-5">
        <h2 id="lng" className="font-semibold">{t("set.language")}</h2>
        <LangSwitch key={sessionEpoch} className="mt-3" accountSave />
      </section>

      <RegionalSettings />

        </>}
      </div>
    </div>
  </div>;
}
