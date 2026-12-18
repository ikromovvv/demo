import type { MatchListDto } from "./api";

export const recordMetrics = ["kills", "assists", "rating", "kd"] as const;
export type RecordMetric = typeof recordMetrics[number];
type RecordMatch = Pick<MatchListDto, "id" | "map_name" | "mine" | "played_at" | "verification">;

export function personalRecords<T extends RecordMatch>(matches: T[]) {
  const best: Partial<Record<RecordMetric, { match: T; value: number }>> = {};
  const played: (T & { mine: NonNullable<T["mine"]> })[] = [];
  const seen = new Set<number>();

  for (const match of matches) {
    if (!match.mine || seen.has(match.id)) continue;
    seen.add(match.id);
    played.push(match as T & { mine: NonNullable<T["mine"]> });
    const { kills, deaths, assists, rating } = match.mine;
    const kd = Number.isFinite(kills) && Number.isFinite(deaths) && kills >= 0 && deaths > 0 ? kills / deaths : null;
    const values = { kills, assists, rating, kd };
    for (const metric of recordMetrics) {
      const value = values[metric];
      if (typeof value === "number" && Number.isFinite(value) && value >= 0 && (!best[metric] || value > best[metric].value)) {
        best[metric] = { match, value };
      }
    }
  }
  return { best, played };
}
