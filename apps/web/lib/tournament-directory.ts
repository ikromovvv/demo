import type { TournamentBrief, TournamentStatus } from "./api";

export type TournamentStatusFilter = "all" | TournamentStatus;

function searchText(value: string, language: string): string {
  return value.toLocaleLowerCase(language).normalize("NFKD").replace(/\p{M}/gu, "").replace(/[ʻʼ‘’]/g, "'");
}

export function filterTournaments(rows: TournamentBrief[], query: string, status: TournamentStatusFilter, language: string): TournamentBrief[] {
  const terms = searchText(query, language).trim().split(/\s+/).filter(Boolean);
  return rows.filter((row) => {
    if (status !== "all" && row.status !== status) return false;
    if (terms.length === 0) return true;
    const fields = searchText(`${row.name} ${row.owner}`, language);
    return terms.every((term) => fields.includes(term));
  });
}

export function hasRegistrationSpace(row: Pick<TournamentBrief, "status" | "players" | "max_players">): boolean {
  return row.status === "open" && row.players < row.max_players;
}
