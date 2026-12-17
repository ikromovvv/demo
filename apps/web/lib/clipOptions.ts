import type { ClipOptions } from "./api";

/** Mirrors services/core-api/matches/pricing.py; the server is the source of truth and re-prices every request. */
export const QUALITY_COST = { "720p": 0, "1080p": 1, "1440p": 3 } as const;
export const FPS_COST = { 60: 0, 120: 4 } as const;
export const SLOWMO_COST = 1;
export const VICTIM_POV_COST = 2;
export const PRIORITY_COST = { fast: 3, standard: 0, economy: 0 } as const;
export const BASE_COST = { moment: 2, round: 3, montage: 4 } as const;

export const DEFAULT_OPTIONS: ClipOptions = {
  quality: "1080p",
  fps: 60,
  format: "16:9",
  hud: true,
  broadcast_hud: false,
  template: "classic",
  beat: false,
  shake: false,
  freeze: false,
  xray: false,
  slowmo: false,
  priority: "standard",
  victim_pov: false,
};

export const HUD_COLORS = {
  default: ["#ffc667", "#64ddff"],
  mint: ["#4de3b1", "#f9a8d4"],
  sunset: ["#7dd3fc", "#ff9966"],
} as const;

export function hudPaletteAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "hud_palette_available" in response
    && response.hud_palette_available === true;
}

export function localizedHudAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "localized_hud_available" in response
    && response.localized_hud_available === true;
}

/** English and non-broadcast requests retain the legacy shape. */
export function withHudLanguage(options: ClipOptions, language: ClipOptions["hud_lang"]): ClipOptions {
  const { hud_lang: _previous, hud_palette, ...base } = options;
  const rest = options.broadcast_hud && hud_palette ? { ...base, hud_palette } : base;
  return options.broadcast_hud && language && language !== "en" ? { ...rest, hud_lang: language } : rest;
}

/** Read the account's current 4K price from the authenticated capability response. */
export function availableUhdSurcharge(response: unknown): number | null {
  if (!response || typeof response !== "object") return null;
  const { uhd_available: available, uhd_surcharge: surcharge } = response as Record<string, unknown>;
  return available === true && typeof surcharge === "number" && Number.isSafeInteger(surcharge) && surcharge >= 0
    ? surcharge : null;
}

/** Only a 4K draft depends on the account's 4K surcharge. */
export function effectiveUhdSurcharge(quality: ClipOptions["quality"], surcharge: number | null): number | null {
  return quality === "2160p" ? surcharge : null;
}

/** Drop stored credit prices and apply only the amount supplied by the current session. */
export function withUhdSurcharge(options: ClipOptions, surcharge: number | null): ClipOptions {
  const { uhd_surcharge: _stored, ...clean } = options;
  if (clean.quality !== "2160p") return clean;
  return surcharge === null ? { ...clean, quality: "1080p" } : { ...clean, uhd_surcharge: surcharge };
}

export const clipCost = (kind: keyof typeof BASE_COST, o: ClipOptions) =>
  BASE_COST[kind] + (o.quality === "2160p" ? o.uhd_surcharge ?? NaN : QUALITY_COST[o.quality]) + FPS_COST[o.fps] + (o.slowmo ? SLOWMO_COST : 0) + (o.victim_pov ? VICTIM_POV_COST : 0) + PRIORITY_COST[o.priority];

/** What a user is about to record, before options are chosen. */
export interface ClipTarget {
  kind: "moment" | "round" | "montage";
  round: number; // moment/round
  rounds: number[]; // montage
  steamid: string;
  initialOptions?: Partial<ClipOptions>;
  crossMatch?: boolean;
  allKills?: boolean; // montage of every kill, not only the detected highlights
}

export const MAX_MONTAGE_ROUNDS = 12;
export const AUTO_MONTAGE_ROUNDS = 6;

export function strongestRounds<T extends { round: number; score: number }>(moments: T[]): T[] {
  const byRound = new Map<number, T>();
  for (const moment of moments) {
    const previous = byRound.get(moment.round);
    if (!previous || moment.score > previous.score) byRound.set(moment.round, moment);
  }
  return [...byRound.values()].sort((a, b) => b.score - a.score || a.round - b.round);
}

export function withHud(options: ClipOptions, mode: "game" | "broadcast" | "none"): ClipOptions {
  return { ...options, hud: mode === "game", broadcast_hud: mode === "broadcast" };
}

export function withTemplate(options: ClipOptions, template: ClipOptions["template"]): ClipOptions {
  if (options.template === template) return normalizeClipOptions(options);
  return normalizeClipOptions({ ...options, template, beat: template === "hype" });
}

export function normalizeClipOptions(options: ClipOptions): ClipOptions {
  const format = options.template === "hype" ? "9:16" : options.template === "square" ? "1:1" : options.format;
  return format === options.format ? options : { ...options, format };
}
