"use client";

import { useState, type FormEvent } from "react";
import { useAccount } from "./AppShell";
import { useT } from "@/lib/i18n";
import { deviceTimeZone, regionalPatch, regionalPreferences, supportsRegionalSettings, type RegionalPatch, type RegionalPreferences } from "@/lib/regional";

const input = "w-full rounded-lg border border-line bg-elevated p-2 text-sm focus:border-primary focus:outline-none";

export function RegionalSettings() {
  const { profile, sessionEpoch, updateRegion } = useAccount();
  if (!profile || !supportsRegionalSettings(profile)) return null;
  return <RegionalForm key={`${profile.id}:${sessionEpoch}`} preferences={regionalPreferences(profile)} save={updateRegion} />;
}

function RegionalForm({ preferences, save }: {
  preferences: RegionalPreferences;
  save: (patch: RegionalPatch) => Promise<RegionalPreferences | null>;
}) {
  const t = useT();
  const [draft, setDraft] = useState(preferences);
  const [baseline, setBaseline] = useState(preferences);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);
  const [zones] = useState(() => {
    try {
      return Array.from(new Set(["UTC", draft.timezone, deviceTimeZone(), ...Intl.supportedValuesOf("timeZone")]));
    } catch {
      return Array.from(new Set(["UTC", draft.timezone, deviceTimeZone()]));
    }
  });

  function setField<K extends keyof RegionalPreferences>(key: K, value: RegionalPreferences[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    setMessage(null);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const change = regionalPatch(baseline, draft);
    if ("error" in change) {
      setMessage({ error: true, text: t(change.error === "region" ? "regional.badRegion" : "regional.badZone") });
      return;
    }
    if (!Object.keys(change.patch).length) return;
    setBusy(true);
    setMessage(null);
    try {
      const saved = await save(change.patch);
      if (saved) {
        setBaseline(saved);
        setDraft(saved);
        setMessage({ error: false, text: t("regional.saved") });
      } else {
        setMessage({ error: true, text: t("regional.failed") });
      }
    } catch (error) {
      setMessage({ error: true, text: error instanceof Error && error.message ? error.message : t("regional.failed") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="regional-heading" className="card p-5">
      <h2 id="regional-heading" className="font-semibold">{t("regional.title")}</h2>
      <form className="mt-3 space-y-3" onSubmit={submit}>
        <fieldset disabled={busy} className="space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={draft.timezone_auto}
              onChange={(event) => {
                const automatic = event.target.checked;
                setDraft((current) => ({
                  ...current, timezone_auto: automatic,
                  timezone: current.timezone_auto && current.timezone === "UTC" ? deviceTimeZone() : current.timezone,
                }));
                setMessage(null);
              }} />
            {t("regional.autoZone")}
          </label>
          {draft.timezone_auto ? <p className="text-xs text-muted">{t("regional.digestUtc")}</p> : (
            <label className="block space-y-1 text-sm">
              <span>{t("regional.timeZone")}</span>
              <input className={input} value={draft.timezone} list="regional-zones" placeholder="Asia/Tashkent"
                maxLength={64} required onChange={(event) => setField("timezone", event.target.value)} />
              <datalist id="regional-zones">{zones.map((zone) => <option key={zone} value={zone} />)}</datalist>
            </label>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1 text-sm">
              <span>{t("regional.region")}</span>
              <input className={input} value={draft.region} maxLength={2} placeholder="UZ" autoCapitalize="characters"
                onChange={(event) => setField("region", event.target.value)} />
              <span className="block text-xs text-muted">{t("regional.regionHelp")}</span>
            </label>
            <label className="block space-y-1 text-sm">
              <span>{t("regional.clock")}</span>
              <select className={input} value={draft.hour_cycle}
                onChange={(event) => setField("hour_cycle", event.target.value as RegionalPreferences["hour_cycle"])}>
                <option value="auto">{t("regional.defaultClock")}</option>
                <option value="h12">{t("regional.h12")}</option>
                <option value="h23">{t("regional.h23")}</option>
              </select>
            </label>
          </div>
        </fieldset>
        <button type="submit" disabled={busy} className="btn-primary rounded-lg px-3 py-2 text-sm disabled:opacity-50">
          {t("regional.save")}
        </button>
        {message && <p role={message.error ? "alert" : "status"} className={message.error ? "text-sm text-error" : "text-sm text-success"}>
          {message.text}
        </p>}
      </form>
    </section>
  );
}
