import type { Api, Me } from "./api.ts";
import type { Lang } from "./i18n.ts";

export interface RegionalPreferences {
  timezone_auto: boolean;
  timezone: string;
  region: string;
  hour_cycle: "auto" | "h12" | "h23";
}

export function validTimeZone(value: string): boolean {
  if (!value || /^[+-]/.test(value)) return false;
  try {
    new Intl.DateTimeFormat("en", { timeZone: value });
    return true;
  } catch {
    return false;
  }
}

export function systemTimeZone(): string {
  try {
    return new Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

export function regionalPreferences(profile: Partial<RegionalPreferences>): RegionalPreferences {
  return {
    timezone_auto: profile.timezone_auto === true,
    timezone: profile.timezone || "UTC",
    region: profile.region || "",
    hour_cycle: profile.hour_cycle === "h12" || profile.hour_cycle === "h23" ? profile.hour_cycle : "auto",
  };
}

export type RegionalPatch = Partial<Pick<RegionalPreferences, "region" | "hour_cycle">> &
  (Pick<RegionalPreferences, "timezone" | "timezone_auto"> | { timezone?: never; timezone_auto?: never });

export function regionalPatch(saved: RegionalPreferences, draft: RegionalPreferences): RegionalPatch {
  const region = draft.region.trim().toUpperCase();
  const timeZone = draft.timezone.trim();
  const fields: Partial<Pick<RegionalPreferences, "region" | "hour_cycle">> = {};
  if (region !== saved.region.trim().toUpperCase()) fields.region = region;
  if (draft.hour_cycle !== saved.hour_cycle) fields.hour_cycle = draft.hour_cycle;

  if (draft.timezone_auto !== saved.timezone_auto || (!draft.timezone_auto && timeZone !== saved.timezone.trim())) {
    return { ...fields, timezone_auto: draft.timezone_auto, timezone: draft.timezone_auto ? "UTC" : timeZone };
  }
  return fields;
}

export function regionalFormats(lang: Lang, profile: Partial<RegionalPreferences>, detectedTimeZone = systemTimeZone()) {
  const prefs = regionalPreferences(profile);
  const locale = /^[A-Z]{2}$/.test(prefs.region) ? `${lang}-${prefs.region}` : lang;
  const selected = prefs.timezone_auto ? detectedTimeZone : prefs.timezone;
  const timeZone = validTimeZone(selected) ? selected : "UTC";
  const hourCycle = prefs.hour_cycle === "auto" ? undefined : prefs.hour_cycle;
  const makeDate = (opts: Intl.DateTimeFormatOptions) => {
    try {
      return new Intl.DateTimeFormat(locale, opts);
    } catch {
      return undefined;
    }
  };

  const dateOnly = makeDate({ dateStyle: "medium", timeZone: "UTC" });
  const date = makeDate({ dateStyle: "medium", timeZone });
  const dateTime = makeDate({ dateStyle: "medium", timeStyle: "short", timeZone, hourCycle });
  const time = makeDate({ hour: "2-digit", minute: "2-digit", timeZone, hourCycle });
  let numbers: Intl.NumberFormat | undefined;
  try {
    numbers = new Intl.NumberFormat(locale);
  } catch {}

  function formatDate(value: string | number | Date, includeTime: boolean) {
    const when = value instanceof Date ? value : new Date(value);
    if (!Number.isFinite(when.getTime())) return "—";
    const calendarDate = typeof value === "string" && /^\d{4}-\d\d-\d\d$/.test(value);
    const formatter = calendarDate ? dateOnly : includeTime ? dateTime : date;
    return formatter?.format(when) ?? when.toISOString().slice(0, calendarDate || !includeTime ? 10 : 16).replace("T", " ");
  }
  return {
    date: (value: string | number | Date) => formatDate(value, false),
    dateTime: (value: string | number | Date) => formatDate(value, true),
    time: (timestamp: string) => {
      const when = new Date(timestamp);
      if (!Number.isFinite(when.getTime())) return "—";
      return time?.format(when) ?? when.toISOString().slice(11, 16);
    },
    number(value: number, options?: Intl.NumberFormatOptions) {
      if (!options) return numbers?.format(value) ?? String(value);
      try {
        return new Intl.NumberFormat(locale, options).format(value);
      } catch {
        return options.minimumFractionDigits === undefined ? String(value) : value.toFixed(options.minimumFractionDigits);
      }
    },
  };
}

export async function saveRegionalPreferences(
  api: Pick<Api, "isCurrentToken" | "call">,
  token: string | null,
  ownerId: number,
  patch: RegionalPatch,
  signal: AbortSignal,
): Promise<Me | null> {
  if (!api.isCurrentToken(token, signal) || !Object.keys(patch).length) return null;
  const profile = await api.call<Me>("/auth/me", patch, "PATCH", signal);
  if (!api.isCurrentToken(token, signal)) return null;
  if (profile?.id !== ownerId || typeof profile.timezone_auto !== "boolean") {
    throw new Error("Missing regional profile");
  }
  return profile;
}
