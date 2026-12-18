import type { BrandingOptions } from "./branding.ts";
import type { RegionalPreferences } from "./regional.ts";
import { leaderboardPath, paginatedLeaderboard, type LeaderboardPayload } from "./leaderboardData.ts";
import { serverAddress, type ClipTemplate, type ClipOptions, type Row, type Team } from "./logic.ts";

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code; }
}

export interface Me extends Partial<RegionalPreferences> { id: number; username: string; steam_id?: string | null; faceit_nickname?: string | null; credits?: number }
export interface MatchListItem { id: number; map_name: string; rounds_played: number; teams: Team[]; created_at: string; played_at: string | null;
  verification: "verified" | "partially_verified" | "unverified"; demo: { source: string }; top_highlights: Record<string, number>;
  mine: { steamid: string; kills: number; deaths: number; assists: number; rating: number | null } | null }
export interface MatchDetail extends MatchListItem { players: Row[]; rounds: { number: number }[]; highlights: { steamid: string; round_number: number; label: string; type: string }[] }
export interface Agg { matches: number; kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null }
export interface Career extends Agg { entry_success_pct: number | null; clutch_attempts: number; clutch_wins: number; utility_damage_per_round: number | null }
export interface Point { match_id: number; map: string; at: string; result: "win" | "loss" | "draw" | null; kd: number | null; adr: number | null; rating: number | null; hs_pct: number | null }
export type Analytics = { available: false; reason: string } | { available: true; career: Career; series: Point[]; form: { last5: Agg; previous5: Agg | null };
  maps: (Agg & { map: string; win_rate: number | null })[] };
export interface MyStats { available: boolean; kd?: number; adr?: number | null; avg_rating?: number | null; kast_pct?: number | null }
export interface Highlight { id: number; type: string; label: string; round: number; kills: number; match_id: number; map: string; at: string; feedback: string; clip_url: string | null; clip_id: number | null; clip_ready_at: string | null; clip_seconds: number | null;
  poster_url: string | null; score: [number, number] | null; steamid: string; clip_options: SavedClipOptions | null }
export interface Video { id: number; status: "queued" | "rendering" | "ready"; url: string | null; seconds: number | null; ready_at: string | null;
  poster_url: string | null; options: SavedClipOptions }
export interface WeaponMatch { match_id: number; map: string; at: string; score: [number, number] | null; kills: number; can_record: boolean; video: Video | null;
  rounds: { round: number; kills: number; headshots: number; video: Video | null }[] }
export interface WeaponKills { weapons: Record<string, number>; steamid: string; matches: WeaponMatch[] }
export interface BoardRow { rank: number; user: string; matches: number; kd: number | null; adr: number | null; rating: number | null; me: boolean }
export interface LeaderboardExclusions { unverified: number; risk: number; flagged: number }
export interface Leaderboard {
  min_matches: number;
  total: number;
  results: BoardRow[];
  me: (Omit<BoardRow, "rank"> & {
    rank: number | null;
    needs: number;
    excluded?: LeaderboardExclusions;
    public?: boolean;
  }) | null;
}
export interface MatchAppeal {
  id: number;
  status: "open" | "accepted" | "rejected";
  message: string;
  decision_note: string;
  created_at: string;
  decided_at: string | null;
}
export interface MatchIntegrity {
  status: "ok" | "held" | "flagged";
  can_appeal: boolean;
  appeals: MatchAppeal[];
}
export interface Notif { id: number; kind: string; url: string; data: Record<string, string | number>; read: boolean; created_at: string }

/** A 404 here means "nothing was recorded for this match": show our own empty text, not an error. */
export const orEmpty = <T>(empty: T) => (e: unknown): T => { if (e instanceof ApiError && e.status === 404) return empty; throw e; };

export class Api {
  readonly base: string;
  token: string | null;
  onExpired: () => void = () => {};
  constructor(base: string, token: string | null = null) {
    const address = serverAddress(base);
    if (address.error) throw new ApiError(address.error, 0, address.error);
    this.base = address.base;
    this.token = token;
  }

  isCurrentToken(token: string | null, signal?: AbortSignal): boolean {
    return !!token && this.token === token && !signal?.aborted;
  }

  expireIfCurrent(token: string | null, signal?: AbortSignal): void {
    if (this.isCurrentToken(token, signal)) this.onExpired();
  }

  async call<T>(path: string, body?: unknown, method?: string, signal?: AbortSignal): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    const token = this.token;
    if (token) headers.Authorization = `Token ${token}`;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const res = await fetch(`${this.base}${path}`, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      redirect: "error",
      signal,
    });
    const data = res.status === 204 ? null : await res.json().catch(() => null);
    if (!res.ok) {
      if (res.status === 401) this.expireIfCurrent(token, signal);
      const first = data && typeof data === "object" ? Object.values(data)[0] : null;
      throw new ApiError(data?.detail ?? (Array.isArray(first) ? String(first[0]) : `HTTP ${res.status}`), res.status, data?.code);
    }
    return data as T;
  }

  login = (username: string, password: string, otp?: string) => this.call<{ token: string }>("/auth/login", { username, password, ...(otp ? { otp } : {}) });
  logout = () => this.call<null>("/auth/logout", {});
  me = () => this.call<Me>("/auth/me");
  matches = (signal?: AbortSignal) => this.call<{ results: MatchListItem[] }>("/matches", undefined, "GET", signal);
  matchesPage = (page: number, signal?: AbortSignal) =>
    this.call<{ results: MatchListItem[]; next: string | null; count?: number }>(`/matches?page=${page}`, undefined, "GET", signal);
  match = (id: number, signal?: AbortSignal) => this.call<MatchDetail>(`/matches/${id}`, undefined, "GET", signal);
  matchIntegrity = (id: number, signal: AbortSignal) => this.call<MatchIntegrity>(`/matches/${id}/integrity`, undefined, "GET", signal);
  openMatchAppeal = (id: number, message: string, signal: AbortSignal) =>
    this.call<MatchAppeal>(`/matches/${id}/appeal`, { message }, "POST", signal);
  renderCapabilities = (signal: AbortSignal) => this.call<unknown>("/render/capabilities", undefined, "GET", signal);
  clips = (id: number, signal?: AbortSignal) => this.call<Clip[]>(`/matches/${id}/clips`, undefined, undefined, signal);
  createMontage = (id: number, request: MontageRequest) => this.call<Clip>(`/matches/${id}/clips`, request);
  previewCrossMatchMontage = (request: CrossMatchMontageRequest) =>
    this.call<MontageQuote>(`/matches/${request.sources[0].match_id}/clips`, { ...request, preview: true });
  createCrossMatchMontage = (request: CrossMatchMontageRequest, quote: string) =>
    this.call<Clip>(`/matches/${request.sources[0].match_id}/clips`, { ...request, quote });
  analytics = () => this.call<Analytics>("/analytics");
  myStats = (signal?: AbortSignal) => this.call<MyStats>("/me/stats", undefined, "GET", signal);
  highlights = (signal?: AbortSignal) => this.call<{ results: Highlight[]; counts: Record<string, number> }>("/highlight-library", undefined, "GET", signal);
  weaponKills = (weapon: string, signal?: AbortSignal) => this.call<WeaponKills>(`/weapon-kills?weapon=${encodeURIComponent(weapon)}`, undefined, "GET", signal);
  rate = (id: number, feedback: "correct" | "wrong" | "") => this.call<unknown>(`/highlights/${id}`, { feedback }, "PATCH");
  leaderboard = async (offset: number, signal?: AbortSignal): Promise<Leaderboard> =>
    paginatedLeaderboard(await this.call<LeaderboardPayload>(leaderboardPath(offset), undefined, "GET", signal), offset);
  notifications = (signal?: AbortSignal) => this.call<{ results: Notif[]; unread: number }>("/auth/notifications", undefined, "GET", signal);
  readNotifications = (selection: import("./alertActions").AlertRead, signal?: AbortSignal) =>
    this.call<{ unread: number }>("/auth/notifications", selection, "POST", signal);
}

export type MontageTemplate = ClipTemplate;
interface MontageEffects extends BrandingOptions { hud_lang?: ClipOptions["hud_lang"]; hud_palette?: ClipOptions["hud_palette"]; template: MontageTemplate; beat: boolean; shake: boolean; freeze: boolean; broadcast_hud: boolean }
type SavedClipOptions = Partial<ClipOptions & MontageEffects>;
export interface MontageOptions extends MontageEffects { quality: "1080p" | "2160p"; uhd_surcharge?: number; fps: 60; format: ClipOptions["format"]; priority: "standard"; xray: false; slowmo: false;
  hud: boolean; victim_pov: boolean }
export interface MontageRequest { kind: "montage"; rounds: number[]; steamid: string; options: MontageOptions }
export interface MontageSource { match_id: number; rounds: number[] }
export type CrossMatchMontageRequest = Omit<MontageRequest, "rounds" | "options"> & { sources: MontageSource[]; options: ClipOptions & Partial<MontageEffects> };
export interface MontageQuote { duration_s: number; credit_cost: number; quote: string }
export interface Clip { id: number; kind: "moment" | "round" | "montage"; round_number: number; rounds: number[]; steamid: string;
  player_name: string; status: "queued" | "rendering" | "ready" | "failed"; error: string; duration_s: number | null; url: string | null;
  options: SavedClipOptions; all_kills: boolean;
  poster: string | null; finished_at: string | null; sources?: MontageSource[] }
export interface Demo { id: number; original_name: string; status: string; error: string; match_id: number | null }
export interface Positions { step: number; tickrate: number; bounds: [number, number, number, number] | null; t_players: string[]; ct_players: string[]; names: Record<string, string>; t: number[];
  p: Record<string, (number[] | null)[]>; kills: { tick: number; attacker: string | null; victim: string; weapon: string; headshot: boolean }[];
  events: { tick: number; end: number | null; kind: "smoke" | "fire" | "flash" | "he" | "plant" | "defuse" | "explode"; x: number; y: number }[] }
export interface Finding { id: string; kind: "issue" | "strength"; severity: number; confidence: "high" | "medium" | "low"; rounds: number[]; params: Record<string, number | string> }
export interface RoundCoachEvent { kind: "kill" | "death" | "assist"; tick: number; seconds: number | null }
export interface RoundCoachAnalysis {
  round: number;
  events: RoundCoachEvent[];
  review: "early_death" | "multi_kill" | "review" | "insufficient";
}
export interface MatchCoach { findings: Finding[]; round_analysis?: RoundCoachAnalysis[] }
export interface CoachProgress { id: string; completed: boolean }
export interface CareerCoach { analysed: number; enough_data: boolean; completed_drills?: string[]; plan: { id: string; matches: number; of: number }[];
  issues: { id: string; matches: number; of: number }[]; strengths: { id: string; matches: number; of: number }[] }
export interface Utility { players: { steamid: string; name: string; smokes: number; flashes: number; hes: number; fires: number; enemies_blinded: number | null; team_blinded: number | null; utility_damage: number }[] }
export interface Economy { rounds: { round: number; winner: string; T: { equip: number; type: BuyType }; CT: { equip: number; type: BuyType } }[];
  record: Record<"T" | "CT", Record<BuyType, { rounds: number; won: number }>> }
export type BuyType = "pistol" | "eco" | "force" | "full";

export interface Friends { friends: { user_id: number; username: string; name: string }[]; incoming: { id: number; user_id: number; username: string; name: string }[]; outgoing: { id: number; user_id: number; username: string }[] }
export type TeamRole = "owner" | "member" | "coach";
export interface TeamRow { id: number; name: string; tag: string; role: TeamRole; members: number }
export interface TeamDetail { id: number; name: string; tag: string; my_role: TeamRole; my_user_id: number; my_share_stats: boolean;
  roster: { user_id: number; name: string; role: TeamRole; share_stats: boolean }[]; invites?: { id: number; username: string; role: TeamRole }[] }
export interface TeamAnalytics { team: Agg | null; members: { user_id: number; name: string; shared: boolean; attention?: boolean; career?: Agg | null }[] }
export interface Invite { id: number; team: string; role: TeamRole; from: string }

export type TFormat = "single" | "double" | "groups";
export type TMode = "solo" | "team";
export type TScoreStatus = "none" | "pending" | "disputed" | "final";
export type TSide = "a" | "b";
export interface TBrief { mode?: TMode; id: number; name: string; format: TFormat; status: "open" | "running" | "finished" | "cancelled"; max_players: number; owner: string; players: number; champion: string | null }
export interface TFixture {
  score_status?: TScoreStatus; score_a?: number | null; score_b?: number | null;
  counter_a?: number | null; counter_b?: number | null;
  my_side?: TSide | null; reported_by?: TSide | null; id: number; bye: boolean; void: boolean; a: { id: number; name: string } | null; b: { id: number; name: string } | null; winner: number | null }
export interface TDetail extends TBrief { description: string; is_owner: boolean; joined: boolean; entries: { id: number; name: string; team_id?: number | null }[];
  stages: { stage: "group" | "playoff" | "main" | "winners" | "losers" | "final"; group: number; rounds: { round: number; fixtures: TFixture[] }[] }[];
  standings: { group: number; rows: { id: number; name: string; wins: number; losses: number }[] }[] }

export interface Profile { username: string; has_password: boolean; profile_visibility: string; stats_visibility: string; match_visibility: string; highlight_visibility: string;
  email_notifications: boolean; weekly_digest: boolean; email_verified: boolean; totp_enabled: boolean }
export interface Session { id: number; browser: string; os: string; ip: string | null; last_seen: string | null; current: boolean }
export interface ConnectedApp {
  app_id: number;
  name: string;
  developer: string;
  scopes: string[];
  since: string | null;
  last_used_at: string | null;
}
export interface Ticket { id: number; subject: string; status: "open" | "answered" | "closed"; updated_at: string }
export interface TicketDetail extends Ticket { messages: { id: number; from_staff: boolean; body: string; at: string }[] }
export interface Billing {
  operator_queue_tier?: "free" | "pro" | "team" | null;
  plan: "free" | "pro";
  subscription?: { active: boolean; period_end: string; cancel_at_period_end: boolean } | null;
  history?: unknown;
  plans?: unknown;
}
