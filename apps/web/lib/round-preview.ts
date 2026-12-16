import type { MatchView } from "./types";

export function previewRounds(match: Pick<MatchView, "rounds" | "kills">, me: string) {
  let wins = 0, losses = 0;
  return match.rounds.map((round) => {
    const side = round.t_players.includes(me) ? "T" : round.ct_players.includes(me) ? "CT" : null;
    const opponents = side === "T" ? round.ct_players : side === "CT" ? round.t_players : [];
    const events = match.kills.filter((e) => e.round === round.number && e.attacker === me &&
      opponents.includes(e.victim) && e.tick >= round.start_tick && e.tick <= round.end_tick);
    const won = !!side && side === round.winner;
    const before = { wins, losses };
    if (won) wins++;
    else if (side && round.winner) losses++;
    return {
      number: round.number, won, events, before, after: { wins, losses },
      start: round.start_tick, duration: round.end_tick - round.start_tick,
    };
  });
}

export function previewFrame(round: ReturnType<typeof previewRounds>[number], elapsed: number) {
  const hits = round.events.filter((e) => e.tick <= round.start + elapsed);
  return {
    score: elapsed >= round.duration ? round.after : round.before,
    kills: hits.length,
    headshots: hits.filter((e) => e.headshot).length,
  };
}
