import type { MontageOptions } from "../api.ts";
import { CLIP_FORMATS, CLIP_TEMPLATES, customHudPalette, lockedClipFormat } from "../logic.ts";

import { normalizeBranding, type BrandingOptions } from "../branding.ts";

export const MAX_MONTAGE_PRESETS = 5;
export const MAX_MONTAGE_PRESET_NAME = 24;

export type MontagePresetSettings = BrandingOptions & Pick<MontageOptions, "template" | "format" | "broadcast_hud" | "hud_palette" | "beat" | "shake" | "freeze">;
export type MontagePreset = { name: string; settings: MontagePresetSettings };

export function montagePresetKey(server: string, accountId: number): string {
  const encodedServer = Array.from(server, (character) => character.codePointAt(0)!.toString(16)).join("-");
  return `montage-presets.v1.${accountId}.${encodedServer}`;
}

function presetName(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const name = value.trim().normalize("NFC");
  return name && name.length <= MAX_MONTAGE_PRESET_NAME && !/[\p{Cc}\p{Cf}]/u.test(name) ? name : null;
}

function presetSettings(value: unknown): MontagePresetSettings | null {
  if (!value || typeof value !== "object") return null;
  const { template, format, broadcast_hud, hud_palette, beat, shake, freeze } = value as Partial<MontagePresetSettings>;
  if (!template || !CLIP_TEMPLATES.includes(template) || !format || !CLIP_FORMATS.includes(format)
    || typeof broadcast_hud !== "boolean" || typeof beat !== "boolean" || typeof shake !== "boolean" || typeof freeze !== "boolean") return null;
  const branding = normalizeBranding(value as Partial<Record<keyof BrandingOptions, unknown>>);
  if (!branding) return null;
  const palette = customHudPalette(broadcast_hud, hud_palette);
  if (broadcast_hud && hud_palette !== undefined && !palette) return null;
  return { template, format: lockedClipFormat(template) ?? format, broadcast_hud, beat, shake, freeze,
    ...(palette ? { hud_palette: palette } : {}), ...branding };
}

export function readMontagePresets(raw: string | null): MontagePreset[] {
  if (!raw || raw.length > 8192) return [];
  try {
    const data: unknown = JSON.parse(raw);
    if (!Array.isArray(data)) return [];
    const entries: MontagePreset[] = [];
    const names = new Set<string>();
    for (const entry of data) {
      if (!entry || typeof entry !== "object") continue;
      const name = presetName(entry.name);
      const settings = presetSettings(entry.settings);
      if (!name || !settings || names.has(name.toLowerCase())) continue;
      entries.push({ name, settings });
      names.add(name.toLowerCase());
      if (entries.length >= MAX_MONTAGE_PRESETS) break;
    }
    return entries;
  } catch {
    return [];
  }
}

export function addMontagePreset(current: MontagePreset[], input: string, options: MontagePresetSettings):
  { presets: MontagePreset[] } | { error: "invalid" | "duplicate" | "limit" } {
  const name = presetName(input);
  const settings = presetSettings(options);
  if (!name || !settings) return { error: "invalid" };
  if (current.some((entry) => entry.name.toLowerCase() === name.toLowerCase())) return { error: "duplicate" };
  if (current.length >= MAX_MONTAGE_PRESETS) return { error: "limit" };
  return { presets: [...current, { name, settings }] };
}

export function removeMontagePreset(current: MontagePreset[], name: string): MontagePreset[] {
  return current.filter((entry) => entry.name !== name);
}
