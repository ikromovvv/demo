import type { RoundCoachAnalysis, RoundCoachEvent } from "./api";

export function chooseCoachRound(rounds: readonly RoundCoachAnalysis[] | undefined, selected: number | null) {
  return rounds?.find((round) => round.round === selected)
    ?? rounds?.find((round) => round.events.length > 0)
    ?? rounds?.[0];
}

export function coachTimeFormat(lang: string) {
  return new Intl.NumberFormat(lang, { maximumFractionDigits: 2 });
}

export function coachEventTime(event: RoundCoachEvent, number: Intl.NumberFormat) {
  if (typeof event.seconds === "number" && Number.isFinite(event.seconds) && event.seconds >= 0) {
    return { key: "coach.round.seconds", n: number.format(event.seconds) } as const;
  }
  return { key: "coach.round.tick", n: String(event.tick) } as const;
}
