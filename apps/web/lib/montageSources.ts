import type { MontageSource } from "./api";
import type { MatchView } from "./types";

/** Only show rounds that have both a parsed round and a highlight for this POV. */
export function montageRounds(match: Pick<MatchView, "rounds" | "highlights">, steamid: string): number[] {
  const played = new Set(match.rounds.map((round) => round.number));
  return [...new Set(match.highlights
    .filter((highlight) => highlight.player === steamid && played.has(highlight.round))
    .map((highlight) => highlight.round))].sort((a, b) => a - b);
}

export const sourceRoundCount = (sources: MontageSource[]) =>
  sources.reduce((total, source) => total + source.rounds.length, 0);

export function toggleSourceRound(sources: MontageSource[], matchId: number, round: number, limit: number): MontageSource[] {
  const source = sources.find((entry) => entry.match_id === matchId);
  if (source?.rounds.includes(round)) {
    return sources.map((entry) => entry === source
      ? { ...entry, rounds: entry.rounds.filter((number) => number !== round) }
      : entry).filter((entry) => entry.rounds.length);
  }
  if (sourceRoundCount(sources) >= limit) return sources;
  if (!source) return [...sources, { match_id: matchId, rounds: [round] }];
  return sources.map((entry) => entry === source
    ? { ...entry, rounds: [...entry.rounds, round].sort((a, b) => a - b) }
    : entry);
}

export function moveMontageSource(sources: MontageSource[], index: number, step: -1 | 1): MontageSource[] {
  const destination = index + step;
  if (index < 0 || index >= sources.length || destination < 0 || destination >= sources.length) return sources;
  const ordered = [...sources];
  [ordered[index], ordered[destination]] = [ordered[destination], ordered[index]];
  return ordered;
}
