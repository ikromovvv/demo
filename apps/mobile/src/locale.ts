import type { Lang } from "./i18n.ts";

const requestedLanguages = ["en", "uz", "ru", "tr", "es", "pt", "de", "fr"] as const;
type RequestedLanguage = (typeof requestedLanguages)[number];
export const languageNames = { en: "English", uz: "O‘zbekcha", ru: "Русский", tr: "Türkçe", es: "Español", pt: "Português", de: "Deutsch", fr: "Français" } satisfies Record<Lang, string>;
export const enabledLanguages = Object.keys(languageNames) as Lang[];
const defaultLanguage: Lang = "en";

export function normalizeLocale(tag: string | null | undefined): RequestedLanguage | undefined {
  const parts = tag?.trim().toLowerCase().split(/[-_]/);
  if (!parts || parts.some((part) => !/^[a-z0-9]{1,8}$/.test(part))) return undefined;
  return requestedLanguages.find((language) => language === parts[0]);
}

export function resolveLanguage(saved?: string | null, system?: string | null): Lang {
  for (const tag of [saved, system]) {
    const candidate = normalizeLocale(tag);
    const enabled = enabledLanguages.find((language) => language === candidate);
    if (enabled) return enabled;
  }
  return defaultLanguage;
}

export function systemLanguage(read = () => Intl.DateTimeFormat().resolvedOptions().locale): Lang {
  try {
    return resolveLanguage(undefined, read());
  } catch {
    return defaultLanguage;
  }
}
