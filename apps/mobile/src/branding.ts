import { isLogoMark } from "./logoMark.ts";

export const BRANDING_FIELDS = ["intro_text", "outro_text", "logo_text", "logo_mark"] as const;
export const TITLE_LENGTH = 32;
export const LOGO_LENGTH = 4;

export type BrandingField = typeof BRANDING_FIELDS[number];
export type BrandingOptions = Partial<Record<BrandingField, string>>;

export function normalizeBranding(input: Partial<Record<BrandingField, unknown>>): BrandingOptions | null {
  const result: BrandingOptions = {};
  for (const key of BRANDING_FIELDS) {
    const value = input[key];
    if (value === undefined || value === "") continue;
    if (key === "logo_mark") {
      if (!isLogoMark(value) || result.logo_text) return null;
      result.logo_mark = value;
      continue;
    }
    if (typeof value !== "string" || value.length > 256 || Array.from(value).length > 128 || /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(value)) return null;
    const normalized = value.normalize("NFC").trim();
    if (!normalized) continue;
    if (key === "logo_text") {
      if (!/^[a-z0-9]{1,4}$/i.test(normalized)) return null;
      result[key] = normalized.toUpperCase();
    } else {
      if (Array.from(normalized).length > TITLE_LENGTH) return null;
      result[key] = normalized;
    }
  }
  return result;
}

export function brandingAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "branding_available" in response
    && response.branding_available === true;
}
