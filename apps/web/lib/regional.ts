export type HourCycle = "auto" | "h12" | "h23";

export interface RegionalPreferences {
  timezone: string;
  timezone_auto: boolean;
  region: string;
  hour_cycle: HourCycle;
}

export function normalizeRegion(value: string): string | null {
  const region = value.trim();
  return /^([a-z]{2})?$/i.test(region) ? region.toUpperCase() : null;
}

export function validTimeZone(zone: string): boolean {
  // Reject numeric offsets accepted by newer versions of Intl.
  if (!/^[a-z][a-z0-9_+/-]*$/i.test(zone)) return false;
  try {
    new Intl.DateTimeFormat("en", { timeZone: zone });
    return true;
  } catch {
    return false;
  }
}

export function regionalPreferences(profile?: Partial<RegionalPreferences> | null): RegionalPreferences {
  const zone = profile?.timezone;
  return {
    timezone: zone || "UTC",
    timezone_auto: profile?.timezone_auto ?? !zone,
    region: normalizeRegion(profile?.region ?? "") ?? "",
    hour_cycle: profile?.hour_cycle === "h12" || profile?.hour_cycle === "h23" ? profile.hour_cycle : "auto",
  };
}

export function deviceTimeZone(read = () => Intl.DateTimeFormat().resolvedOptions().timeZone): string {
  try {
    const zone = read();
    return validTimeZone(zone) ? zone : "UTC";
  } catch {
    return "UTC";
  }
}

export function matchDateOptions(locale: string, withTime = false): Intl.DateTimeFormatOptions {
  // Some Intl implementations display abbreviated Uzbek months as M01–M12.
  const numeric = /^uz(?:-|$)/i.test(locale);
  if (!withTime && !numeric) return { dateStyle: "medium" };
  return {
    day: numeric ? "2-digit" : "numeric",
    month: numeric ? "2-digit" : "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } as const : {}),
  };
}

export function regionalFormats(language: string, preferences: RegionalPreferences, systemZone: string) {
  const region = normalizeRegion(preferences.region);
  const locale = region ? `${language}-${region}` : language;
  const requestedZone = preferences.timezone_auto ? systemZone : preferences.timezone;
  const timeZone = validTimeZone(requestedZone) ? requestedZone : "UTC";
  const dates = new Map<string, Intl.DateTimeFormat>();
  const numbers = new Map<string, Intl.NumberFormat>();
  return {
    locale,
    date(value: string | number | Date, options: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeStyle: "short" }) {
      const date = new Date(value);
      if (!Number.isFinite(date.getTime())) return "—";
      const hasTime = options.timeStyle || options.hour;
      const hourCycle = hasTime && preferences.hour_cycle !== "auto" ? preferences.hour_cycle : undefined;
      try {
        const calendarDate = typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
        const effective = { ...options, timeZone: calendarDate ? "UTC" : timeZone, hourCycle };
        const key = JSON.stringify(effective);
        let formatter = dates.get(key);
        if (!formatter) {
          formatter = new Intl.DateTimeFormat(locale, effective);
          dates.set(key, formatter);
        }
        const formatted = formatter.format(date);
          if (!/^uz(?:-|$)/i.test(locale) || !/M(0[1-9]|1[0-2])/.test(formatted)) return formatted;
          const months = ["yanvar","fevral","mart","aprel","may","iyun","iyul","avgust","sentabr","oktabr","noyabr","dekabr"];
          return formatted.replace(/(\d{4}) M(0[1-9]|1[0-2]) (\d{1,2})/, (_, y, m, d) => d+"-"+months[Number(m)-1]+" "+y)
            .replace(/M(0[1-9]|1[0-2])/, (_, n) => months[Number(n) - 1]);
      } catch {
        return date.toISOString();
      }
    },
    number(value: number, options?: Intl.NumberFormatOptions) {
      try {
        const key = JSON.stringify(options ?? {});
        let formatter = numbers.get(key);
        if (!formatter) {
          formatter = new Intl.NumberFormat(locale, options);
          // Keep only common formats for this locale, even if callers vary precision or currency.
          if (numbers.size < 8) numbers.set(key, formatter);
        }
        return formatter.format(value);
      } catch {
        return options?.currency ? `${options.currency} ${value}` : String(value);
      }
    },
  };
}

export type RegionalPatch = Partial<RegionalPreferences>;

export function supportsRegionalSettings(profile?: Partial<RegionalPreferences> | null): boolean {
  return typeof profile?.timezone_auto === "boolean";
}

export function regionalPatch(previous: RegionalPreferences, draft: RegionalPreferences):
  { patch: RegionalPatch } | { error: "region" | "timezone" } {
  const region = normalizeRegion(draft.region);
  if (region === null) return { error: "region" };
  const timezone = draft.timezone_auto ? "UTC" : draft.timezone.trim();
  const patch: RegionalPatch = {};
  if (region !== previous.region) patch.region = region;
  if (draft.hour_cycle !== previous.hour_cycle) patch.hour_cycle = draft.hour_cycle;
  if (draft.timezone_auto !== previous.timezone_auto || (!draft.timezone_auto && timezone !== previous.timezone)) {
    if (!validTimeZone(timezone)) return { error: "timezone" };
    patch.timezone_auto = draft.timezone_auto;
    patch.timezone = timezone;
  }
  return { patch };
}

/** Keep a profile update scoped to the credential and account that initiated it. */
export async function saveRegionalPreferences<T extends { id: number } & Partial<RegionalPreferences>>(
  patch: RegionalPatch,
  accountId: number,
  readToken: () => string | null,
  update: (patch: RegionalPatch, token: string) => Promise<T>,
  expectedToken: string | null,
): Promise<T | null> {
  if (!expectedToken || readToken() !== expectedToken) return null;
  try {
    const profile = await update(patch, expectedToken);
    if (readToken() !== expectedToken || profile?.id !== accountId || !supportsRegionalSettings(profile)) return null;
    return Object.entries(patch).every(([key, value]) => profile[key as keyof RegionalPreferences] === value)
      ? profile
      : null;
  } catch (error) {
    if (readToken() !== expectedToken) return null;
    throw error;
  }
}
