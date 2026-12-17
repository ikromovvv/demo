import type { Lang } from "../i18n.ts";
import type { RoundCoachAnalysis, RoundCoachEvent } from "../api.ts";

export function selectedRoundAnalysis(rounds: RoundCoachAnalysis[], selected: number | null) {
  return rounds.find(({ round }) => round === selected)
    ?? rounds.find(({ events }) => events.length > 0)
    ?? rounds[0];
}

export function roundEventTime(event: RoundCoachEvent, lang: Lang) {
  if (event.seconds === null || !Number.isFinite(event.seconds) || event.seconds < 0) {
    return { key: "coach.roundAnalysis.tick" as const, value: event.tick };
  }
  const value = new Intl.NumberFormat(lang, { maximumFractionDigits: 2 }).format(event.seconds);
  return { key: "coach.roundAnalysis.seconds" as const, value };
}
