// Mirrors the parser output contract (services/parser-worker) and core-api match detail.
export type Side = "T" | "CT";

export interface PlayerStat {
  steamid: string;
  name: string;
  rounds: number;
  kills: number;
  deaths: number;
  assists: number;
  headshot_kills: number;
  damage: number;
  utility_damage: number;
  opening_kills: number;
  opening_deaths: number;
  clutch_attempts: number;
  clutch_wins: number;
  multi_kills: Record<"1k" | "2k" | "3k" | "4k" | "5k", number>;
  kd: number | null;
  adr: number | null;
  hs_pct: number | null;
  kast_pct: number | null;
  entry_success_pct: number | null;
  rating: number | null;
  rating_formula: string;
  is_me?: boolean;
}

export interface RoundInfo {
  number: number;
  winner: Side | "" | null;
  reason: string | null;
  start_tick: number;
  end_tick: number;
  t_players: string[];
  ct_players: string[];
}

export interface KillEvent {
  tick: number;
  round: number;
  victim: string;
  attacker: string | null;
  assister: string | null;
  weapon: string;
  headshot: boolean;
  penetrated: number;
  noscope: boolean;
  thrusmoke: boolean;
  attackerblind: boolean;
}

export interface TeamInfo {
  name: string;
  start_side: Side;
  players: string[];
  score: number;
}

export interface HighlightInfo {
  id?: number;
  type: string;
  round: number;
  player: string;
  label: string;
  start_tick: number;
  end_tick: number;
  evidence_ticks: number[];
}

export interface MatchView {
  id: string;
  map: string;
  roundsPlayed: number;
  tickrate: number;
  verification: "verified" | "partially_verified" | "unverified";
  source: string;
  warnings: string[];
  players: PlayerStat[];
  rounds: RoundInfo[];
  highlights: HighlightInfo[];
  kills: KillEvent[];
  teams: TeamInfo[];
  durationSeconds: number | null;
  createdAt: string | null;
  isSample: boolean;
}
