import { validMark } from "./logoMark.ts";
import type { ClipOptions } from "./api";

export const MAX_PRESETS = 5;
export const MAX_PRESET_NAME = 24;
const MAX_STORAGE_LENGTH = 8192;

type PresetOptions = Omit<ClipOptions, "priority" | "weapon" | "victim_pov" | "slowmo" | "uhd_surcharge" | "hud_lang">;
export type MontagePreset = { name: string; options: PresetOptions };

export function presetStorageKey(accountId: number | null, apiRoot: string): string | null {
  return accountId !== null && Number.isSafeInteger(accountId) && accountId > 0
    ? `demolens.montage-presets.v1:${encodeURIComponent(apiRoot)}:${accountId}`
    : null;
}

export function presetName(value: string): string | null {
  const name = value.normalize("NFC").trim().replace(/\s+/g, " ");
  return name && name.length <= MAX_PRESET_NAME && !/[\p{Cc}\p{Cf}]/u.test(name) ? name : null;
}

export function samePresetName(left: string, right: string): boolean {
  return left.toLowerCase() === right.toLowerCase();
}

const record = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : null;

export const BRAND_FIELDS = ["intro_text", "outro_text", "logo_text"] as const;
type Branding = Pick<ClipOptions, typeof BRAND_FIELDS[number] | "logo_mark">;

export function brandingAvailable(response: unknown): boolean {
  return record(response)?.branding_available === true;
}

export function readBranding(input: Partial<Record<keyof Branding, unknown>>): Branding | null {
  const result: Branding = {};
  for (const key of BRAND_FIELDS) {
    const raw = input[key];
    if (raw === undefined) continue;
    if (typeof raw !== "string" || raw.length > 256 || Array.from(raw).length > 128 || /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(raw)) return null;
    const value = raw.trim().normalize("NFC");
    if (!value) continue;
    if (key === "logo_text") {
      if (!/^[A-Za-z0-9]{1,4}$/.test(value)) return null;
      result[key] = value.toUpperCase();
    } else {
      if (Array.from(value).length > 32) return null;
      result[key] = value;
    }
  }
  const mark = input.logo_mark;
  if (mark !== undefined && mark !== "") {
    if (!validMark(mark) || result.logo_text) return null;
    result.logo_mark = mark;
  }
  return result;
}

export function withoutBranding<T extends Branding>(options: T) {
  const { intro_text, outro_text, logo_text, logo_mark, ...rest } = options;
  return rest;
}

function readOptions(input: unknown): PresetOptions | null {
  const options = record(input);
  if (!options) return null;
  const branding = readBranding(options);
  if (!branding) return null;
  const { quality, fps, format, template, hud, broadcast_hud, hud_palette, beat, shake, freeze, xray } = options;
  if (
    (quality !== "720p" && quality !== "1080p" && quality !== "1440p" && quality !== "2160p") ||
    (fps !== 60 && fps !== 120) ||
    (format !== "16:9" && format !== "4:3" && format !== "4:3-stretched" && format !== "9:16" && format !== "1:1") ||
    (template !== "classic" && template !== "pulse" && template !== "cinema" && template !== "hype" && template !== "square") ||
    (hud_palette !== undefined && hud_palette !== "mint" && hud_palette !== "sunset") ||
    typeof hud !== "boolean" || typeof broadcast_hud !== "boolean" ||
    typeof beat !== "boolean" || typeof shake !== "boolean" || typeof freeze !== "boolean" ||
    typeof xray !== "boolean"
  ) return null;

  return {
    ...branding, quality, fps, template, format: template === "hype" ? "9:16" : template === "square" ? "1:1" : format,
    ...(broadcast_hud && hud_palette ? { hud_palette } : {}),
    hud: hud && !broadcast_hud, broadcast_hud, beat, shake, freeze, xray,
  };
}

export function makePreset(nameInput: string, optionsInput: ClipOptions): MontagePreset | null {
  const name = presetName(nameInput);
  const options = readOptions(optionsInput);
  return name && options ? { name, options } : null;
}

export function readPresets(raw: string | null): MontagePreset[] {
  if (!raw || raw.length > MAX_STORAGE_LENGTH) return [];
  try {
    const data = record(JSON.parse(raw));
    if (data?.version !== 1 || !Array.isArray(data.presets)) return [];
    const found: MontagePreset[] = [];
    for (const item of data.presets) {
      const entry = record(item);
      if (typeof entry?.name !== "string") continue;
      const name = presetName(entry.name);
      const options = readOptions(entry.options);
      if (!name || !options || found.some((preset) => samePresetName(preset.name, name))) continue;
      found.push({ name, options });
      if (found.length === MAX_PRESETS) break;
    }
    return found;
  } catch {
    return [];
  }
}

export function writePresets(presets: MontagePreset[]): string {
  return JSON.stringify({ version: 1, presets });
}

export function applyPreset(options: ClipOptions, preset: MontagePreset): ClipOptions {
  // Preserve the current request’s HUD language, priority and scope. Presets only carry presentation settings.
  const { uhd_surcharge: _stored, hud_palette: _palette, ...current } = options;
  return { ...withoutBranding(current), ...preset.options };
}
