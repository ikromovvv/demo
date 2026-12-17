import type { Clip, CrossMatchMontageRequest, MatchDetail, MontageOptions, MontageRequest, MontageSource, MontageTemplate } from "../api.ts";
import { clipCost, CLIP_DEFAULTS, customHudPalette, normalizeClipOptions, type ClipOptions, type HudPalette } from "../logic.ts";

import { BRANDING_FIELDS, normalizeBranding, type BrandingOptions } from "../branding.ts";

export const MAX_MONTAGE_ROUNDS = 12;
const AUTO_MONTAGE_ROUNDS = 6;
export const MONTAGE_CREDITS = clipCost("montage", CLIP_DEFAULTS);

const HIGHLIGHT_WEIGHT: Record<string, number> = {
  ace: 10, "4k": 9, clutch: 8, "3k": 7, multi_kill: 6,
  noscope: 5, wallbang: 4, round_winner: 2, entry_frag: 1,
};

export interface MontageRound { round: number; types: string[]; score: number }

export function montageRounds(match: Pick<MatchDetail, "mine" | "rounds" | "highlights">): MontageRound[] {
  const mine = match.mine?.steamid;
  if (!mine) return [];
  const valid = new Set(match.rounds.map(({ number }) => number));
  const byRound = new Map<number, Set<string>>();
  for (const h of match.highlights) {
    if (h.steamid !== mine || !valid.has(h.round_number)) continue;
    const types = byRound.get(h.round_number) ?? new Set();
    types.add(h.type);
    byRound.set(h.round_number, types);
  }
  return [...byRound].map(([round, found]) => {
    const weight = (type: string) => HIGHLIGHT_WEIGHT[type] ?? 0;
    const types = [...found].sort((a, b) => weight(b) - weight(a));
    // Rank by the strongest play first, then reward different highlights in the round.
    const score = weight(types[0]) * 100 + types.reduce((sum, type) => sum + weight(type), 0);
    return { round, types, score };
  }).sort((a, b) => a.round - b.round);
}

export function autoMontageRounds(rounds: MontageRound[]): number[] {
  return [...rounds].sort((a, b) => b.score - a.score || a.round - b.round)
    .slice(0, AUTO_MONTAGE_ROUNDS).map(({ round }) => round).sort((a, b) => a - b);
}

export function toggleMontageRound(selected: number[], round: number): number[] {
  if (selected.includes(round)) return selected.filter((n) => n !== round);
  return selected.length < MAX_MONTAGE_ROUNDS ? [...selected, round] : selected;
}

export function montageRequest(steamId: string | undefined, candidates: MontageRound[], selected: number[],
  choices: { template: MontageTemplate; format?: MontageOptions["format"]; broadcast?: boolean; hudLanguage?: ClipOptions["hud_lang"]; hudPalette?: HudPalette; branding?: BrandingOptions; beat?: boolean; shake?: boolean; freeze?: boolean; victim_pov?: boolean; uhdSurcharge?: number | null }): MontageRequest | null {
  const valid = new Set(candidates.map(({ round }) => round));
  const rounds = [...new Set(selected)].sort((a, b) => a - b);
  if (!steamId || !rounds.length || rounds.length > MAX_MONTAGE_ROUNDS || rounds.some((round) => !valid.has(round))) return null;
  const { template, format = "16:9", broadcast = false, beat = template === "hype", shake = false, freeze = false, victim_pov = false, uhdSurcharge = null } = choices;
  const branding = normalizeBranding(choices.branding ?? {});
  if (!branding) return null;
  const hudPalette = customHudPalette(broadcast, choices.hudPalette);
  const options = normalizeClipOptions<MontageOptions>({ quality: uhdSurcharge === null ? "1080p" : "2160p",
    ...(uhdSurcharge === null ? {} : { uhd_surcharge: uhdSurcharge }), fps: 60, format, priority: "standard",
    ...(broadcast && choices.hudLanguage && choices.hudLanguage !== "en" ? { hud_lang: choices.hudLanguage } : {}),
    ...(hudPalette ? { hud_palette: hudPalette } : {}),
    ...branding,
    xray: false, slowmo: false, template, beat, shake, freeze, broadcast_hud: broadcast, hud: !broadcast, victim_pov });
  return { kind: "montage", steamid: steamId, rounds, options };
}

export function crossMatchMontageRequest(first: MontageRequest | null, matchId: number, additional: MontageSource[]): CrossMatchMontageRequest | null {
  if (!first || !additional.length || additional.length >= MAX_MONTAGE_ROUNDS) return null;
  const sources = [{ match_id: matchId, rounds: first.rounds }, ...additional.map(({ match_id, rounds }) => ({
    match_id, rounds: [...new Set(rounds)].sort((a, b) => a - b),
  }))];
  if (new Set(sources.map(({ match_id }) => match_id)).size !== sources.length
    || sources.some(({ rounds }) => !rounds.length)
    || sources.reduce((total, { rounds }) => total + rounds.length, 0) > MAX_MONTAGE_ROUNDS) return null;
  return { kind: first.kind, steamid: first.steamid, options: first.options, sources };
}

export function existingMontage(clips: Clip[], request: MontageRequest | null): Clip | undefined {
  if (!request) return;
  const { options, rounds, steamid } = request;
  const keys = (Object.keys(options) as (keyof MontageOptions)[]).filter((key) => key !== "uhd_surcharge");
  return clips.find((clip) => {
    if (clip.kind !== "montage" || clip.status === "failed" || clip.all_kills || clip.sources?.length || clip.options?.weapon || clip.steamid !== steamid) return false;
    if (clip.rounds.length !== rounds.length || !clip.rounds.every((round, index) => round === rounds[index])) return false;
    const stored = { template: "classic", broadcast_hud: false, beat: clip.options?.template === "hype", shake: false, freeze: false, victim_pov: false, ...clip.options };
    if ((stored.hud_lang ?? "en") !== (options.hud_lang ?? "en")
      || (stored.hud_palette ?? "default") !== (options.hud_palette ?? "default")) return false;
    if (BRANDING_FIELDS.some((key) => (stored[key] ?? "") !== (options[key] ?? ""))) return false;
    return keys.every((key) => stored[key] === options[key]);
  });
}

export function repeatCrossMatchMontage(clip: Clip, options: ClipOptions): CrossMatchMontageRequest {
  if (!clip.sources?.length) throw new Error("No cross-match sources");
  const { uhd_surcharge: _stored, hud_lang: _oldLanguage, hud_palette: _oldPalette,
    intro_text: _intro, outro_text: _outro, logo_text: _logo, logo_mark: _mark, ...saved } = clip.options;
  return { kind: "montage", steamid: clip.steamid, sources: clip.sources, options: normalizeClipOptions({ ...saved, ...options }) };
}
