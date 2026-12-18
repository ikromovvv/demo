import type { FaceitMatchDto } from "./api";

export function faceitStats(rows: FaceitMatchDto[]) {
  let wins = 0, results = 0, kills = 0, deaths = 0, pairs = 0, assists = 0, assistsKnown = 0;
  const seen = new Set<string>();
  for (const row of rows) {
    if (seen.has(row.faceit_match_id)) continue;
    seen.add(row.faceit_match_id);
    if (row.won != null) {
      results++;
      if (row.won) wins++;
    }
    if (row.kills != null && row.deaths != null) {
      pairs++;
      kills += row.kills;
      deaths += row.deaths;
    }
    if (row.assists != null) {
      assists += row.assists;
      assistsKnown++;
    }
  }
  return {
    matches: seen.size,
    wins, results, pairs,
    rate: results ? 100 * wins / results : null,
    kd: deaths ? kills / deaths : null,
    kda: [pairs ? kills : null, pairs ? deaths : null, assistsKnown ? assists : null],
  };
}
