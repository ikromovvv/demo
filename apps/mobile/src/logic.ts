import type { BrandingOptions } from "./branding.ts";
import type { Clip } from "./api.ts";

/* Pure helpers: no React Native imports, so they run under `node --test`. */

export interface Team { name: string; players: string[]; score: number }
export interface Row { steamid: string; name: string; kills: number; deaths: number; assists: number; damage: number; rounds: number; rating?: number | null }

function localHost(host: string): boolean {
  if (host === "localhost" || host === "[::1]") return true;
  if (!/^(?:\d{1,3}\.){3}\d{1,3}$/.test(host)) return false;
  const [a, b] = host.split(".").map(Number);
  return a === 127 || a === 10 || (a === 192 && b === 168) || (a === 172 && b >= 16 && b <= 31);
}

type ServerAddress = { base: string; error?: never } | { base?: never; error: "badServer" | "httpsRequired" };

export function serverAddress(input: string, development = typeof __DEV__ !== "undefined" && __DEV__): ServerAddress {
  const value = input.trim();
  const match = /^(?:(https?):\/\/)?(\[[\da-f:.]+\]|[a-z\d.-]+)(:\d+)?(\/[^\s?#\\]*)?$/i.exec(value);
  if (!match) return { error: "badServer" };
  const [, scheme, host, port = "", path = ""] = match;
  if (!host.startsWith("[") && (host.length > 253 || host.split(".").some((label) => !/^[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?$/i.test(label)))) {
    return { error: "badServer" };
  }
  try {
    const local = localHost(host.toLowerCase());
    const protocol = scheme?.toLowerCase() ?? (development && local ? "http" : "https");
    const url = new URL(`${protocol}://${host}${port}${path}`);
    if (url.port === "0" || (!host.startsWith("[") && url.hostname !== host.toLowerCase())) return { error: "badServer" };
    if (url.protocol === "http:" && (!development || !local || !localHost(url.hostname))) return { error: "httpsRequired" };
    return { base: `${url.origin}${url.pathname.replace(/\/+$/, "") || "/api/v1"}` };
  } catch {
    return { error: "badServer" };
  }
}

/** Score from the player's side first; `won` is null for a draw or when we do not know which team is theirs. */
export function score(teams: Team[], steamid: string | null | undefined): { mine: number; theirs: number; won: boolean | null } | null {
  if (teams.length < 2) return null;
  const i = teams.findIndex((t) => !!steamid && t.players.includes(steamid));
  const [a, b] = i === 1 ? [teams[1], teams[0]] : [teams[0], teams[1]];
  return { mine: a.score, theirs: b.score, won: i < 0 || a.score === b.score ? null : a.score > b.score };
}

export const adr = (r: Row): number | null => (r.rounds ? Math.round((r.damage / r.rounds) * 10) / 10 : null);

/** Players of each team, most kills first. */
export function board(teams: Team[], rows: Row[]): { team: Team; rows: Row[] }[] {
  return teams.map((team) => ({ team, rows: rows.filter((r) => team.players.includes(r.steamid)).sort((a, b) => b.kills - a.kills || a.deaths - b.deaths) }));
}

export const show = (v: number | null | undefined, digits = 0): string => (v === null || v === undefined ? "–" : v.toFixed(digits));

/** "de_mirage" -> "Mirage". */
export const mapLabel = (map: string): string => {
  const s = map.replace(/^de_/, "");
  return s ? s[0].toUpperCase() + s.slice(1) : map;
};

const pad = (n: number) => String(n).padStart(2, "0");
export const day = (iso: string): string => { const d = new Date(iso); return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`; };

/** Newest first, cut into one group per calendar day. */
export function byDay<T extends { created_at: string; played_at: string | null }>(items: T[], formatDay = day): { day: string; items: T[] }[] {
  const at = (x: T) => x.played_at ?? x.created_at;
  const out: { day: string; items: T[] }[] = [];
  for (const item of [...items].sort((a, b) => +new Date(at(b)) - +new Date(at(a)))) {
    const d = formatDay(at(item));
    const last = out[out.length - 1];
    if (last && last.day === d) last.items.push(item); else out.push({ day: d, items: [item] });
  }
  return out;
}

/** Points of a trend line inside a w×h box with padding p; a flat series sits on the bottom edge. */
export function trend(values: number[], w: number, h: number, p: number): { x: number; y: number }[] {
  const lo = Math.min(...values), span = Math.max(...values) - lo || 1;
  return values.map((v, i) => ({ x: values.length < 2 ? w / 2 : p + (i * (w - 2 * p)) / (values.length - 1), y: h - p - ((v - lo) / span) * (h - 2 * p) }));
}

export interface PlayerNumbers { kills: number; rounds: number; adr: number | null; kast_pct: number | null; hs_pct: number | null; entry_success_pct: number | null;
  opening_kills: number; opening_deaths: number; utility_damage: number }
export type Takeaway = { tone: "good" | "warn"; key: "adr" | "kast" | "entryGood" | "entryBad" | "hs" | "util"; vars: Record<string, string | number> };

/** The website's rule-based takeaways (apps/web/lib/data.ts `insights`), same thresholds. */
export function takeaways(p: PlayerNumbers, lobby: PlayerNumbers[]): Takeaway[] {
  const out: Takeaway[] = [];
  const adrs = lobby.map((x) => x.adr).filter((v): v is number => typeof v === "number");
  const avg = adrs.reduce((a, b) => a + b, 0) / Math.max(adrs.length, 1);
  if (p.adr !== null && p.adr >= avg * 1.2) out.push({ tone: "good", key: "adr", vars: { v: p.adr.toFixed(1), avg: avg.toFixed(1) } });
  if (p.kast_pct !== null && p.kast_pct >= 75) out.push({ tone: "good", key: "kast", vars: { v: p.kast_pct.toFixed(1) } });
  if (p.entry_success_pct !== null && p.opening_kills + p.opening_deaths >= 3)
    out.push(p.entry_success_pct >= 50 ? { tone: "good", key: "entryGood", vars: { k: p.opening_kills, d: p.opening_deaths } } : { tone: "warn", key: "entryBad", vars: { k: p.opening_kills, d: p.opening_deaths } });
  if (p.hs_pct !== null && p.kills >= 5 && p.hs_pct < 30) out.push({ tone: "warn", key: "hs", vars: { v: p.hs_pct.toFixed(1), k: p.kills } });
  if (p.utility_damage < 50 * (p.rounds / 12)) out.push({ tone: "warn", key: "util", vars: { hp: p.utility_damage, r: p.rounds } });
  return out.slice(0, 3);
}

/** The five radar axes of the website, each as a share 0..1 of its scale. */
export function radar(p: PlayerNumbers): { key: "firepower" | "consistency" | "entry" | "precision" | "utility"; share: number }[] {
  const share = (v: number | null, max: number) => Math.max(0, Math.min((v ?? 0) / max, 1));
  return [
    { key: "firepower", share: share(p.adr, 120) }, { key: "consistency", share: share(p.kast_pct, 100) }, { key: "entry", share: share(p.entry_success_pct, 100) },
    { key: "precision", share: share(p.hs_pct, 70) }, { key: "utility", share: share(p.rounds ? p.utility_damage / p.rounds : 0, 15) },
  ];
}

/** World position -> square picture of side `size`, keeping the aspect ratio; world Y grows up, screen Y grows down. */
export function projector(b: [number, number, number, number], size: number, pad: number): (x: number, y: number) => [number, number] {
  const [x0, y0, x1, y1] = b;
  const k = (size - 2 * pad) / Math.max(x1 - x0, y1 - y0, 1);
  const ox = (size - (x1 - x0) * k) / 2, oy = (size - (y1 - y0) * k) / 2;
  return (x, y) => [ox + (x - x0) * k, size - (oy + (y - y0) * k)];
}

/** A player's position `cur` ticks into the round (samples every `step` ticks), blended between two samples; null if not sampled. */
export function sampleAt(samples: (number[] | null)[], cur: number, step: number): number[] | null {
  const i = Math.max(0, Math.min(samples.length - 1, Math.floor(cur / step)));
  const f = Math.max(0, Math.min(1, cur / step - i));
  const a = samples[i], b = samples[i + 1];
  if (a && b) return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2], f < 0.5 ? a[3] : b[3]];
  return a ?? b ?? null;
}

export const NEW_HOURS = 48;
/** A video is "new" until it has been watched, and only for two days after it was recorded. */
export function isNewClip(id: number, readyAt: string | null, seen: ReadonlySet<number>, now: number): boolean {
  return !!readyAt && !seen.has(id) && now - Date.parse(readyAt) < NEW_HOURS * 3600_000;
}

export function primaryMomentClips(clips: Clip[], steamid: string | undefined, rounds: ReadonlySet<number>): Map<number, Clip> {
  const primary = new Map<number, Clip>();
  for (const clip of clips) {
    if (clip.kind !== "moment" || clip.options?.weapon || clip.steamid !== steamid || !rounds.has(clip.round_number)) continue;
    const previous = primary.get(clip.round_number);
    const ready = clip.status === "ready";
    const previousReady = previous?.status === "ready";
    if (!previous || (ready && !previousReady) || (ready === previousReady && clip.id > previous.id)) {
      primary.set(clip.round_number, clip);
    }
  }
  return primary;
}

export function duration(seconds: number | null | undefined): string {
  if (!seconds) return "";
  const rounded = Math.round(seconds);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, "0")}`;
}

export const CLIP_FORMATS = ["16:9", "4:3", "4:3-stretched", "9:16", "1:1"] as const;
export const CLIP_TEMPLATES = ["classic", "pulse", "cinema", "hype", "square"] as const;
export type ClipTemplate = typeof CLIP_TEMPLATES[number];
export const HUD_PALETTES = ["default", "mint", "sunset"] as const;
export type HudPalette = typeof HUD_PALETTES[number];
export interface ClipOptions extends BrandingOptions { quality: "720p" | "1080p" | "1440p" | "2160p"; uhd_surcharge?: number; fps: 60 | 120; format: typeof CLIP_FORMATS[number]; hud: boolean; xray: boolean; slowmo: boolean; priority: "fast" | "standard" | "economy"; victim_pov: boolean; weapon?: string; template?: ClipTemplate; beat?: boolean; broadcast_hud?: boolean; hud_lang?: import("./i18n.ts").Lang; hud_palette?: Exclude<HudPalette, "default"> }
export const CLIP_HUD_MODES = ["game", "broadcast", "none"] as const;
export type ClipHudMode = typeof CLIP_HUD_MODES[number];

export function clipHudMode(options: ClipOptions): ClipHudMode {
  return options.broadcast_hud ? "broadcast" : options.hud ? "game" : "none";
}

export function withClipHud(options: ClipOptions, mode: ClipHudMode): ClipOptions {
  return { ...options, hud: mode === "game", broadcast_hud: mode === "broadcast" };
}

export function lockedClipFormat(template: ClipTemplate | undefined): ClipOptions["format"] | null {
  return template === "hype" ? "9:16" : template === "square" ? "1:1" : null;
}

export function normalizeClipOptions<T extends ClipOptions>(options: T): Omit<T, "format"> & Pick<ClipOptions, "format"> {
  const format = lockedClipFormat(options.template);
  return format && format !== options.format ? { ...options, format } : options;
}

export const CLIP_DEFAULTS: ClipOptions = { quality: "1080p", fps: 60, format: "16:9", hud: true, xray: false, slowmo: false, priority: "standard", victim_pov: false };
export const EXTRA_COST = { quality: { "720p": 0, "1080p": 1, "1440p": 3 }, fps: { 60: 0, 120: 4 }, slowmo: 1, victim_pov: 2, priority: { fast: 3, standard: 0, economy: 0 } } as const;
/** Credits for a clip; the server's table (core-api matches/pricing.py) is the one that charges. */
export type ClipKind = "moment" | "round" | "montage";
const BASE_COST: Record<ClipKind, number> = { moment: 2, round: 3, montage: 4 };
export function localizedHudAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "localized_hud_available" in response
    && response.localized_hud_available === true;
}

/** English and non-broadcast requests retain the legacy shape. */
export function withHudLanguage(options: ClipOptions, language: ClipOptions["hud_lang"]): ClipOptions {
  const { hud_lang: _previous, ...rest } = options;
  return options.broadcast_hud && language && language !== "en" ? { ...rest, hud_lang: language } : rest;
}

export function hudPaletteAvailable(response: unknown): boolean {
  return !!response && typeof response === "object" && "hud_palette_available" in response
    && response.hud_palette_available === true;
}

/** Return only a supported custom palette for the broadcast HUD. */
export function customHudPalette(broadcast: boolean | undefined, palette: unknown): ClipOptions["hud_palette"] {
  return broadcast && (palette === "mint" || palette === "sunset") ? palette : undefined;
}

export function withHudPalette(options: ClipOptions, palette: HudPalette | undefined): ClipOptions {
  const { hud_palette: _previous, ...rest } = options;
  const custom = customHudPalette(rest.broadcast_hud, palette);
  return custom ? { ...rest, hud_palette: custom } : rest;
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

export const clipCost = (kind: ClipKind, o: ClipOptions): number => BASE_COST[kind] + (o.quality === "2160p" ? o.uhd_surcharge ?? NaN : EXTRA_COST.quality[o.quality]) + EXTRA_COST.fps[o.fps]
  + (o.slowmo ? EXTRA_COST.slowmo : 0) + (o.victim_pov ? EXTRA_COST.victim_pov : 0) + EXTRA_COST.priority[o.priority];

const WEAPONS: Record<string, string> = {
  ak47: "AK-47", awp: "AWP", m4a1: "M4A4", m4a1_silencer: "M4A1-S", galilar: "Galil", famas: "FAMAS", aug: "AUG", sg556: "SG 553",
  ssg08: "SSG 08", scar20: "SCAR-20", g3sg1: "G3SG1", deagle: "Deagle", usp_silencer: "USP-S", hkp2000: "P2000", glock: "Glock",
  p250: "P250", fiveseven: "Five-SeveN", tec9: "Tec-9", elite: "Dual Berettas", cz75a: "CZ75", revolver: "R8", mac10: "MAC-10", mp9: "MP9",
  mp7: "MP7", mp5sd: "MP5-SD", ump45: "UMP-45", p90: "P90", bizon: "Bizon", nova: "Nova", xm1014: "XM1014", mag7: "MAG-7",
  sawedoff: "Sawed-Off", m249: "M249", negev: "Negev", hegrenade: "HE", inferno: "Molotov", knife: "Pichoq", taser: "Zeus",
};
export const weaponName = (w: string): string => WEAPONS[w] ?? w.toUpperCase();

export function renderRequestErrorKey(error: unknown) {
  if (!(error instanceof Error) || !("code" in error)) return undefined;
  if (error.code === "mp4_storage_full") return "clip.mp4StorageFull";
  if (error.code === "mp4_storage_unknown") return "clip.mp4StorageUnknown";
  if (error.code === "operator_capacity_unavailable") return "clip.capacityUnavailable";
  if (error.code === "hud_lang_unavailable") return "hud.agent";
  if (error.code === "logo_mark_unavailable") return "logo.agent";
  if (error.code === "branding_unavailable") return "branding.agent";
  if (error.code === "hud_palette_unavailable") return "hud.paletteAgent";
  return undefined;
}

export function clipStorageErrorKey(error: string | undefined) {
  if (error === "MP4 storage limit exceeded.") return "clip.mp4StorageFull";
  if (error === "MP4 storage usage is unknown.") return "clip.mp4StorageUnknown";
  return undefined;
}
