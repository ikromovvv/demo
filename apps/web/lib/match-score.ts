import type { MatchView, Side } from "./types";

/** Which side a player was on in a round, and the final score from their team's perspective. */
export function teamScore(m: MatchView, steamid: string) {
  let mine = 0;
  let theirs = 0;
  for (const r of m.rounds) {
    const side: Side | null = r.t_players.includes(steamid) ? "T" : r.ct_players.includes(steamid) ? "CT" : null;
    if (!side || (r.winner !== "T" && r.winner !== "CT")) continue;
    if (r.winner === side) mine++;
    else theirs++;
  }
  return { mine, theirs };
}

/** Prefer explicit team scores. Older matches can use complete round evidence. */
export function matchResult(m: MatchView, steamid: string) {
  const mine = m.teams.filter((team) => team.players.includes(steamid));
  let score: { mine: number; theirs: number };
  if (m.teams.length === 2 && mine.length === 1 && m.teams.every((team) => Number.isInteger(team.score) && team.score >= 0)) {
    const other = m.teams.find((team) => team !== mine[0])!;
    score = { mine: mine[0].score, theirs: other.score };
  } else {
    score = teamScore(m, steamid);
    if (score.mine + score.theirs !== m.roundsPlayed) return null;
  }
  if (score.mine + score.theirs === 0) return null;
  const outcome: "win" | "loss" | "draw" = score.mine > score.theirs ? "win" : score.mine < score.theirs ? "loss" : "draw";
  return { ...score, outcome };
}
