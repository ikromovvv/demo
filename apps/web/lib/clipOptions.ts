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
  xray: false,
  slowmo: false,
  priority: "standard",
  victim_pov: false,
};

export const clipCost = (kind: keyof typeof BASE_COST, o: ClipOptions) =>
  BASE_COST[kind] + QUALITY_COST[o.quality] + FPS_COST[o.fps] + (o.slowmo ? SLOWMO_COST : 0) + (o.victim_pov ? VICTIM_POV_COST : 0) + PRIORITY_COST[o.priority];

/** What a user is about to record, before options are chosen. */
export interface ClipTarget {
  kind: "moment" | "round" | "montage";
  round: number; // moment/round
  rounds: number[]; // montage
  steamid: string;
  allKills?: boolean; // montage of every kill, not only the detected highlights
}
