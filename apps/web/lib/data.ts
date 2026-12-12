import sample from "@/data/sample-match.json";
import type { T } from "./i18n";
import type { KillEvent, MatchView, PlayerStat, Side, TeamInfo } from "./types";

/** Anonymized output of the real parser on a real FACEIT demo (see docs/PHASE0_REPORT.md). */
export const SAMPLE_ME = "player01";

export function sampleMatch(): MatchView {
  const players = (sample.players as PlayerStat[]).map((p) => ({ ...p, is_me: p.steamid === SAMPLE_ME }));
  return {
    id: "sample",
    map: sample.match.map,
    roundsPlayed: sample.match.rounds_played,
    tickrate: sample.match.tickrate,
    verification: "unverified",
    source: "Manual upload",
    warnings: sample.warnings,
    players,
    rounds: sample.rounds.map((r) => ({ ...r, winner: r.winner as Side })),
    highlights: sample.highlights,
    kills: sample.kills as KillEvent[],
    teams: sample.match.teams as TeamInfo[],
    durationSeconds: sample.match.duration_seconds,
    createdAt: null,
    isSample: true,
  };
}

/** My team first. Falls back to round-1 rosters for matches parsed before teams existed. */
export function sides(m: MatchView, me: string): { mine: TeamInfo; theirs: TeamInfo } {
  let teams = m.teams;
  if (teams.length !== 2) {
    const s = teamScore(m, me);
    const mates = [...teammates(m, me)];
    const others = m.players.map((p) => p.steamid).filter((id) => !mates.includes(id));
    teams = [
      { name: "team.yours", start_side: "T", players: mates, score: s.mine },
      { name: "team.opp", start_side: "CT", players: others, score: s.theirs },
    ];
  }
  const mine = teams.find((t) => t.players.includes(me)) ?? teams[0];
  const theirs = teams.find((t) => t !== mine) ?? teams[1];
  return { mine, theirs };
}

/** Strips FACEIT's "team_" prefix; translates the fallback names used when a demo has no clan names. */
export const prettyTeam = (name: string, t?: T) =>
  t && (name === "team.yours" || name === "team.opp") ? t(name) : name.replace(/^team_/, "");

/** Which side a player was on in a round, and the final score from their team's perspective. */
export function teamScore(m: MatchView, steamid: string) {
  let mine = 0;
  let theirs = 0;
  for (const r of m.rounds) {
    const side: Side | null = r.t_players.includes(steamid) ? "T" : r.ct_players.includes(steamid) ? "CT" : null;
    if (!side || !r.winner) continue;
    if (r.winner === side) mine++;
    else theirs++;
  }
  return { mine, theirs, won: mine > theirs };
}

export function teammates(m: MatchView, steamid: string): Set<string> {
  const first = m.rounds[0];
  if (!first) return new Set();
  return new Set(first.t_players.includes(steamid) ? first.t_players : first.ct_players);
}

export const fmt = (v: number | null | undefined, digits = 0, suffix = "") =>
  v === null || v === undefined ? "—" : `${v.toFixed(digits)}${suffix}`;

export const mapLabel = (map: string) =>
  map.replace(/^de_/, "").replace(/^\w/, (c) => c.toUpperCase());

export interface Insight {
  tone: "good" | "warn";
  text: string;
  evidence: string;
}

/**
 * Rule-based insights (NOT the AI Coach — that is Phase 5). Each one cites the stat it is
 * derived from, so nothing is stated without evidence (spec §5.8 principle applied early).
 */
export function insights(p: PlayerStat, lobby: PlayerStat[], t: T): Insight[] {
  const out: Insight[] = [];
  const avg = (k: keyof PlayerStat) => {
    const vals = lobby.map((x) => x[k]).filter((v): v is number => typeof v === "number");
    return vals.reduce((a, b) => a + b, 0) / Math.max(vals.length, 1);
  };
  if (p.adr !== null && p.adr >= avg("adr") * 1.2)
    out.push({ tone: "good", text: t("ins.adr"), evidence: t("ins.adrEv", { v: fmt(p.adr, 1), avg: avg("adr").toFixed(1) }) });
  if (p.kast_pct !== null && p.kast_pct >= 75)
    out.push({ tone: "good", text: t("ins.kast"), evidence: `KAST ${fmt(p.kast_pct, 1, "%")} (≥ 75%)` });
  if (p.entry_success_pct !== null && p.opening_kills + p.opening_deaths >= 3) {
    out.push(
      p.entry_success_pct >= 50
        ? { tone: "good", text: t("ins.entryGood"), evidence: t("ins.entryEv", { k: p.opening_kills, d: p.opening_deaths }) }
        : { tone: "warn", text: t("ins.entryBad"), evidence: t("ins.entryEv", { k: p.opening_kills, d: p.opening_deaths }) },
    );
  }
  if (p.hs_pct !== null && p.kills >= 5 && p.hs_pct < 30)
    out.push({ tone: "warn", text: t("ins.hs"), evidence: t("ins.hsEv", { v: fmt(p.hs_pct, 1, "%"), k: p.kills }) });
  if (p.utility_damage < 50 * (p.rounds / 12))
    out.push({ tone: "warn", text: t("ins.util"), evidence: t("ins.utilEv", { hp: p.utility_damage, r: p.rounds }) });
  return out.slice(0, 3);
}
