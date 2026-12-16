import type { Row, Team } from "./logic";

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code; }
}

export interface Me { id: number; username: string; steam_id?: string | null; faceit_nickname?: string | null }
export interface MatchListItem { id: number; map_name: string; rounds_played: number; teams: Team[]; created_at: string; played_at: string | null;
  verification: "verified" | "partially_verified" | "unverified"; demo: { source: string }; top_highlights: Record<string, number>;
  mine: { steamid: string; kills: number; deaths: number; assists: number; rating: number | null } | null }
export interface MatchDetail extends MatchListItem { players: Row[]; highlights: { steamid: string; round_number: number; label: string; type: string }[] }
export interface Agg { matches: number; kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null }
export interface Career extends Agg { entry_success_pct: number | null; clutch_attempts: number; clutch_wins: number; utility_damage_per_round: number | null }
export interface Point { match_id: number; map: string; at: string; result: "win" | "loss" | "draw" | null; kd: number | null; adr: number | null; rating: number | null; hs_pct: number | null }
export type Analytics = { available: false; reason: string } | { available: true; career: Career; series: Point[]; form: { last5: Agg; previous5: Agg | null };
  maps: (Agg & { map: string; win_rate: number | null })[] };
export interface MyStats { available: boolean; kd?: number; adr?: number | null; avg_rating?: number | null; kast_pct?: number | null }
export interface Highlight { id: number; type: string; label: string; round: number; kills: number; match_id: number; map: string; at: string; feedback: string }
export interface BoardRow { rank?: number; user: string; matches: number; kd: number | null; adr: number | null; rating: number | null; me: boolean }
export interface Leaderboard { min_matches: number; results: BoardRow[]; me: (BoardRow & { needs: number }) | null }
export interface Notif { id: number; kind: string; url: string; data: Record<string, string | number>; read: boolean; created_at: string }

export class Api {
  base: string;
  token: string | null;
  onExpired: () => void = () => {};
  constructor(base: string, token: string | null = null) { this.base = base; this.token = token; }

  private async call<T>(path: string, body?: unknown, method?: string): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (this.token) headers.Authorization = `Token ${this.token}`;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const res = await fetch(`${this.base}${path}`, { method: method ?? (body === undefined ? "GET" : "POST"), headers, body: body === undefined ? undefined : JSON.stringify(body) });
    const data = res.status === 204 ? null : await res.json().catch(() => null);
    if (!res.ok) {
      if (res.status === 401 && this.token) this.onExpired();
      const first = data && typeof data === "object" ? Object.values(data)[0] : null;
      throw new ApiError(data?.detail ?? (Array.isArray(first) ? String(first[0]) : `HTTP ${res.status}`), res.status, data?.code);
    }
    return data as T;
  }

  login = (username: string, password: string, otp?: string) => this.call<{ token: string }>("/auth/login", { username, password, ...(otp ? { otp } : {}) });
  logout = () => this.call<null>("/auth/logout", {});
  me = () => this.call<Me>("/auth/me");
  matches = () => this.call<{ results: MatchListItem[] }>("/matches");
  match = (id: number) => this.call<MatchDetail>(`/matches/${id}`);
  analytics = () => this.call<Analytics>("/analytics");
  myStats = () => this.call<MyStats>("/me/stats");
  highlights = () => this.call<{ results: Highlight[]; counts: Record<string, number> }>("/highlight-library");
  rate = (id: number, feedback: "correct" | "wrong" | "") => this.call<unknown>(`/highlights/${id}`, { feedback }, "PATCH");
  leaderboard = () => this.call<Leaderboard>("/leaderboard");
  notifications = () => this.call<{ results: Notif[]; unread: number }>("/auth/notifications");
  readAll = () => this.call<{ unread: number }>("/auth/notifications", { all: true });
}
