export const LANGS = { en: "English", uz: "Oʻzbekcha", ru: "Русский", tr: "Türkçe", es: "Español", pt: "Português", de: "Deutsch", fr: "Français" } as const;
export type Lang = keyof typeof LANGS;
export const DEFAULT_LANG = "en" satisfies Lang;
export const LANGUAGE_STORAGE_KEY = "demolens.lang";

export function localeLanguage(tag: string): string | undefined {
  try {
    return new Intl.Locale(tag.trim()).language;
  } catch {
    return undefined;
  }
}

function enabledLanguage(tag: string | null): Lang | undefined {
  const language = tag ? localeLanguage(tag) : undefined;
  return language && Object.hasOwn(LANGS, language) ? (language as Lang) : undefined;
}

export function resolveLanguage(readPreference: () => string | null, browserLanguages: readonly string[]): Lang {
  try {
    const saved = enabledLanguage(readPreference());
    if (saved) return saved;
  } catch {
    // Storage can be unavailable in private or restricted browser contexts.
  }
  for (const tag of browserLanguages) {
    const language = enabledLanguage(tag);
    if (language) return language;
  }
  return DEFAULT_LANG;
}

export function persistLanguage(lang: Lang, writePreference: (lang: Lang) => void): void {
  try {
    writePreference(lang);
  } catch {
    // Keep the selection for this page session when storage is unavailable.
  }
}

export type LanguageSaveResult = "saved" | "failed" | "stale";

export async function syncAccountLanguage(
  language: Lang,
  readToken: () => string | null,
  loadApi: () => Promise<{ updateMe: (patch: { language: Lang }, token: string) => Promise<{ language?: string }> }>,
): Promise<LanguageSaveResult> {
  try {
    const token = readToken();
    if (!token) return "stale";
    try {
      const { updateMe } = await loadApi();
      if (readToken() !== token) return "stale";
      const profile = await updateMe({ language }, token);
      if (readToken() !== token) return "stale";
      return profile?.language === language ? "saved" : "failed";
    } catch {
      return readToken() === token ? "failed" : "stale";
    }
  } catch {
    return "failed";
  }
}
