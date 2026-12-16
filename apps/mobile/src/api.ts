import type { Row, Team } from "./logic";

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code; }
}

export interface Me { id: number; username: string; steam_id?: string | null }
export interface MatchListItem { id: number; map_name: string; rounds_played: number; teams: Team[]; created_at: string; played_at: string | null;
  mine: { steamid: string; kills: number; deaths: number; assists: number; rating: number | null } | null }
export interface MatchDetail extends MatchListItem { players: Row[]; highlights: { steamid: string; round_number: number; label: string }[] }
export interface Agg { matches: number; kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null }
export type Analytics = { available: false; reason: string } | { available: true; career: Agg; maps: (Agg & { map: string; win_rate: number | null })[] };
export interface Notif { id: number; kind: string; data: Record<string, string | number>; read: boolean; created_at: string }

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
  notifications = () => this.call<{ results: Notif[]; unread: number }>("/auth/notifications");
  readAll = () => this.call<{ unread: number }>("/auth/notifications", { all: true });
}
