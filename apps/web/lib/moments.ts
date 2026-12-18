import type { T } from "./i18n";
import type { HighlightInfo, KillEvent, MatchView } from "./types";

/** "Best moments": detector highlights grouped per (round, player), ranked, enriched with the kill feed. */
export interface MomentKill {
  victim: string;
  weapon: string;
  headshot: boolean;
  wallbang: boolean;
  noscope: boolean;
  thrusmoke: boolean;
  at: string; // m:ss into the round
}

export interface Moment {
  key: string;
  round: number;
  player: string;
  playerName: string;
  isMine: boolean;
  primary: string; // ace | 4k | clutch | 3k | multi_kill | wallbang | noscope
  title: string;
  tags: string[];
  score: number;
  kills: MomentKill[];
  seconds: number;
  highlights: HighlightInfo[];
}

const IGNORE = new Set(["entry_frag", "round_winner"]);

function weight(h: HighlightInfo): number {
  switch (h.type) {
    case "ace": return 100;
    case "4k": return 80;
    case "clutch": {
      const x = Number(/1v(\d)/.exec(h.label)?.[1] ?? 1);
      return 45 + x * 10; // 1v1 55 … 1v5 95
    }
    case "3k": return 60;
    case "multi_kill": return 30;
    case "wallbang": return 28;
    case "noscope": return 26;
    default: return 0;
  }
}

export const MOMENT_LABEL: Record<string, string> = {
  ace: "ACE", "4k": "4K", "3k": "3K", clutch: "CLUTCH", multi_kill: "MULTI KILL", wallbang: "WALLBANG", noscope: "NO-SCOPE",
};

const fmtClock = (s: number) => `${Math.floor(s / 60)}:${String(Math.max(0, Math.floor(s % 60))).padStart(2, "0")}`;

export const prettyWeapon = (w: string) =>
  ({ ak47: "AK-47", m4a1_silencer: "M4A1-S", m4a1: "M4A4", awp: "AWP", deagle: "Desert Eagle", usp_silencer: "USP-S",
     glock: "Glock-18", mac10: "MAC-10", mp9: "MP9", galilar: "Galil AR", famas: "FAMAS", ssg08: "SSG 08",
     hegrenade: "HE Grenade", inferno: "Molotov", p250: "P250", tec9: "Tec-9", fiveseven: "Five-SeveN",
     cz75a: "CZ75-Auto", sg556: "SG 553", aug: "AUG", scar20: "SCAR-20", g3sg1: "G3SG1", knife: "Knife",
     planted_c4: "C4", world: "World" } as Record<string, string>)[w] ?? w.toUpperCase();

export function bestMoments(m: MatchView, me: string, t: T): Moment[] {
  const names = Object.fromEntries(m.players.map((p) => [p.steamid, p.name]));
  const roundStart = Object.fromEntries(m.rounds.map((r) => [r.number, r.start_tick]));
  const groups = new Map<string, HighlightInfo[]>();
  for (const h of m.highlights) {
    if (IGNORE.has(h.type)) continue;
    const k = `${h.round}:${h.player}`;
    groups.set(k, [...(groups.get(k) ?? []), h]);
  }

  const byAttacker = new Map<string, KillEvent[]>();
  for (const kill of m.kills) {
    if (!kill.attacker || kill.victim === kill.attacker) continue;
    const key = `${kill.round}:${kill.attacker}`;
    if (!groups.has(key)) continue;
    const bucket = byAttacker.get(key);
    if (bucket) bucket.push(kill);
    else byAttacker.set(key, [kill]);
  }
  const moments: Moment[] = [];
  for (const [key, hs] of groups) {
    const sorted = [...hs].sort((a, b) => weight(b) - weight(a));
    const top = sorted[0];
    const { round, player } = top;
    const roundKills = (byAttacker.get(key) ?? []).sort((a, b) => a.tick - b.tick);
    const evidence = new Set(sorted.flatMap((h) => h.evidence_ticks));
    const shown = top.type === "clutch" || ["ace", "4k", "3k"].includes(top.type) ? roundKills : roundKills.filter((k) => evidence.has(k.tick));
    const kills = shown.map((k) => ({
      victim: names[k.victim] ?? k.victim,
      weapon: prettyWeapon(k.weapon),
      headshot: k.headshot,
      wallbang: k.penetrated > 0,
      noscope: k.noscope,
      thrusmoke: k.thrusmoke,
      at: fmtClock((k.tick - (roundStart[round] ?? k.tick)) / m.tickrate),
    }));
    const start = Math.min(...sorted.map((h) => h.start_tick));
    const end = Math.max(...sorted.map((h) => h.end_tick));
    const tags = [...new Set(sorted.map((h) => (h.type === "clutch" ? h.label.replace("Clutch ", "") : MOMENT_LABEL[h.type] ?? h.type)))];
    const hsCount = kills.filter((k) => k.headshot).length;
    let title = top.label;
    if (["ace", "4k", "3k"].includes(top.type)) title = t("mo.kills", { n: kills.length }) + (hsCount ? ` · ${hsCount} HS` : "");
    if (top.type === "clutch") title = t("mo.clutch", { x: top.label.replace("Clutch ", "") });
    if (top.type === "multi_kill") title = t("mo.multi", { n: kills.length || 2 });
    if (top.type === "wallbang") title = t("mo.wallbang");
    if (top.type === "noscope") title = t("mo.noscope");
    moments.push({
      key,
      round,
      player,
      playerName: names[player] ?? player,
      isMine: player === me,
      primary: top.type,
      title,
      tags,
      score: sorted.reduce((s, h, i) => s + weight(h) * (i === 0 ? 1 : 0.25), 0) + (hsCount >= 3 ? 5 : 0),
      kills,
      seconds: Math.round((end - start) / m.tickrate),
      highlights: sorted,
    });
  }
  return moments.sort((a, b) => b.score - a.score || Number(b.isMine) - Number(a.isMine) || a.round - b.round);
}

export function fmtDuration(s: number | null, t: T) {
  if (s === null) return null;
  return t("dur", { m: Math.floor(s / 60), s: String(s % 60).padStart(2, "0") });
}
