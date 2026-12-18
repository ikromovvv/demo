"use client";

import { readChatReply } from "./chatStream.ts";
import { getToken, TOKEN_KEY } from "./sessionToken.ts";
import type { RegionalPreferences } from "./regional";
import type { BillingSponsor } from "./billingSponsor";
import type { HighlightInfo, KillEvent, MatchView, PlayerStat, RoundInfo, Side, TeamInfo } from "./types";

export { getToken, TOKEN_KEY } from "./sessionToken.ts";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "/api/v1";
export const SESSION_CHANGED = "demolens:session-changed";

export const setToken = (t: string | null) => {
  if (t) window.localStorage.setItem(TOKEN_KEY, t);
  else window.localStorage.removeItem(TOKEN_KEY);
  window.dispatchEvent(new Event(SESSION_CHANGED));
};

function apiFetch(path: string, init: RequestInit) {
  const token = getToken();
  return fetch(`${API_URL}${path}`, {
    ...init,
    headers: { ...(token ? { Authorization: `Token ${token}` } : {}), ...(init.headers ?? {}) },
  });
}

async function readJson<T>(res: Response): Promise<T> {
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    // DRF returns {"field": ["msg", ...]} or {"non_field_errors": [...]} or {"detail": "..."}
    const rec = body && typeof body === "object" ? (body as Record<string, string | string[]>) : null;
    const msg = rec
      ? Object.entries(rec).filter(([k]) => k !== "code").flatMap(([, v]) => v).join(" ")
      : res.status === 429 ? "Too many attempts. Please wait a minute." : res.statusText;
    throw Object.assign(new Error(msg || `HTTP ${res.status}`), {
      status: res.status,
      retryAfter: Number(res.headers?.get("Retry-After") ?? 0),
      // Machine-readable reason (e.g. the AI budget), for localized UI text.
      ...(rec && typeof rec.code === "string" ? { code: rec.code } : {}),
    });
  }
  return body as T;
}

export async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  return readJson<T>(await apiFetch(path, init));
}

export const login = (username: string, password: string, otp?: string) =>
  call<{ token: string }>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, ...(otp ? { otp } : {}) }),
  });

const jpost = <T,>(path: string, body: unknown) =>
  call<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const forgotPassword = (email: string) => jpost<{ sent: true }>("/auth/password/forgot", { email });
export const resetPassword = (token: string, password: string) => jpost<{ reset: true }>("/auth/password/reset", { token, password });
export const changePassword = (current: string, password: string) => jpost<{ token: string }>("/auth/password/change", { current, password });
export interface TwoFactorStatus { enabled: boolean; recovery_left: number; has_password: boolean }
export const twoFactorStatus = () => call<TwoFactorStatus>("/auth/2fa/status");
export const twoFactorSetup = () => jpost<{ secret: string; uri: string }>("/auth/2fa/setup", {});
export const twoFactorEnable = (code: string) => jpost<{ recovery_codes: string[] }>("/auth/2fa/enable", { code });
export const twoFactorDisable = (password: string, code: string) => jpost<{ enabled: false }>("/auth/2fa/disable", { password, code });

export const register = (username: string, email: string, password: string) =>
  call<{ token: string }>("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, email, password }),
  });

export interface Me extends Partial<RegionalPreferences> {
  language?: string;
  id: number;
  username: string;
  email: string | null;
  email_verified?: boolean;
  is_staff?: boolean;
  admin_scopes?: string[];
  oauth?: Record<string, string>;
  role: string;
  steam_id: string | null;
  faceit_id: string | null;
  faceit_nickname: string;
  has_password: boolean;
  credits: number;
  show_steam_id?: boolean;
  profile_visibility?: string;
  stats_visibility?: string;
  match_visibility?: string;
  highlight_visibility?: string;
  email_notifications?: boolean;
  weekly_digest?: boolean;
}

export const getMe = () => call<Me>("/auth/me");
export const updateMe = (patch: Partial<Pick<Me, "username" | "show_steam_id" | "profile_visibility" | "stats_visibility" | "match_visibility" | "highlight_visibility" | "email_notifications" | "weekly_digest">> & Partial<RegionalPreferences> & { language?: string }, token?: string) =>
  call<Me>("/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Token ${token}` } : {}) },
    body: JSON.stringify(patch),
  });
export const logout = () => {
  const token = getToken();
  return call<null>("/auth/logout", { method: "POST" }).finally(() => {
    if (getToken() === token) setToken(null);
  });
};

/** Starts Steam OpenID or FACEIT OAuth. With a token this links the provider to the signed-in account. */
export async function providerSignIn(provider: "steam" | "faceit", next: string) {
  const { url } = await call<{ url: string }>(`/auth/${provider}/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ next }),
  });
  window.location.assign(url);
}

/** Swaps the one-time code from the provider callback for an API token. */
export const loginExchange = (code: string, otp?: string) =>
  call<{ token: string; user: Me }>("/auth/exchange", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, ...(otp ? { otp } : {}) }),
  });

export const providerUnlink = (provider: "steam" | "faceit") => call<Me>(`/auth/${provider}/unlink`, { method: "POST" });

export interface DemoDto {
  id: number;
  original_name: string;
  status: string;
  error: string;
  match_id: number | null;
  created_at: string;
}

export const uploadDemo = (file: File) => {
  const fd = new FormData();
  fd.append("file", file);
  return call<DemoDto>("/demos/upload", { method: "POST", body: fd });
};

export const demoProgress = (ids: number[], signal: AbortSignal) =>
  call<{ results: Pick<DemoDto, "id" | "status" | "error" | "match_id">[] }>(`/demos/progress?ids=${ids.join(",")}`, { signal, cache: "no-store" });

export const listDemos = () => call<{ results: DemoDto[] }>("/demos");
export const getDemo = (id: number) => call<DemoDto>(`/demos/${id}`);

export interface MatchListDto {
  id: number;
  map_name: string;
  rounds_played: number;
  teams: TeamInfo[];
  duration_seconds: number | null;
  verification: MatchView["verification"];
  created_at: string;
  played_at: string | null;
  demo: DemoDto & { source: string };
  top_highlights: Record<string, number>;
  mine: { steamid: string; kills: number; deaths: number; assists: number; rating: number | null } | null;
  clips: number;
}

interface MatchDto extends MatchListDto {
  tickrate: number;
  warnings: string[];
  players: PlayerStat[];
  rounds: (Omit<RoundInfo, "winner"> & { winner: string })[];
  highlights: (Omit<HighlightInfo, "round" | "player"> & { round_number: number; steamid: string })[];
  kills: KillEvent[];
}

export interface FaceitMatchDto {
  faceit_match_id: string;
  map: string;
  score: [number, number] | null; // my team first, when known
  won: boolean | null;
  kills: number | null;
  deaths: number | null;
  assists: number | null;
  adr: number | null;
  finished_at: number | null; // unix seconds
  match_id: number | null; // DemoLens match, once the demo is imported
  import_state: "importing" | "failed" | null;
  import_error: string;
}
export async function importFaceitMatch(id: string, automatic = false) {
  const init: RequestInit = automatic
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ automatic: true }) }
    : { method: "POST" };
  const result = await call<{ state?: unknown } | null>(`/faceit/matches/${encodeURIComponent(id)}/import`, init);
  if (result?.state !== "done" && result?.state !== "importing") throw new Error("Unexpected FACEIT import status");
  return { state: result.state };
}
export interface FaceitHistoryDto {
  results: FaceitMatchDto[];
  linked: boolean;
  error?: string;
  auto_import_enabled?: boolean;
  downloads_available?: boolean;
}
export const listFaceitMatches = () => call<FaceitHistoryDto>("/faceit/matches?sparse=1");

export interface MyStats {
  available: boolean;
  matches?: number;
  kd?: number;
  adr?: number | null;
  hs_pct?: number | null;
  avg_rating?: number | null;
  kast_pct?: number | null;
}
export const getMyStats = () => call<MyStats>("/me/stats");

export const listMatches = (page = 1) => call<{ results: MatchListDto[]; next: string | null }>(page === 1 ? "/matches" : `/matches?page=${page}`);

export async function getMatch(id: string): Promise<MatchView> {
  const m = await call<MatchDto>(`/matches/${id}`);
  return {
    id: String(m.id),
    map: m.map_name,
    roundsPlayed: m.rounds_played,
    tickrate: m.tickrate,
    verification: m.verification,
    source: m.demo.source.replace("_", " "),
    warnings: m.warnings,
    players: m.players,
    rounds: m.rounds.map((r) => ({ ...r, winner: (r.winner || null) as Side | null })),
    highlights: m.highlights.map((h) => ({ ...h, round: h.round_number, player: h.steamid })),
    kills: m.kills ?? [],
    teams: m.teams ?? [],
    durationSeconds: m.duration_seconds,
    createdAt: m.played_at ?? m.created_at,
    isSample: false,
  };
}

/* ---------- rendered POV clips ---------- */
export const renderCapabilities = (token: string, signal: AbortSignal) =>
  call<unknown>("/render/capabilities", { signal, headers: { Authorization: `Token ${token}` } });

export interface ClipOptions {
  quality: "720p" | "1080p" | "1440p" | "2160p";
  uhd_surcharge?: number;
  fps: 60 | 120;
  format: "16:9" | "4:3" | "4:3-stretched" | "9:16" | "1:1";
  hud: boolean;
  broadcast_hud: boolean;
  intro_text?: string;
  outro_text?: string;
  logo_mark?: string;
  logo_text?: string;
  hud_palette?: "mint" | "sunset";
  hud_lang?: import("./locale").Lang;
  template: "classic" | "pulse" | "cinema" | "hype" | "square";
  beat: boolean;
  shake: boolean;
  freeze: boolean;
  xray: boolean;
  slowmo: boolean;
  victim_pov: boolean;
  weapon?: string;
  priority: "fast" | "standard" | "economy";
}

export interface MontageSource {
  match_id: number;
  rounds: number[];
}

export interface MontageQuote {
  duration_s: number;
  credit_cost: number;
  quote: string;
}

export interface Clip {
  poster?: string | null;
  id: number;
  kind: "moment" | "round" | "montage";
  round_number: number; // 0 for montages
  rounds: number[];
  all_kills?: boolean;
  sources: MontageSource[];
  steamid: string;
  player_name: string;
  status: "queued" | "rendering" | "ready" | "failed";
  error: string;
  options: Partial<ClipOptions>;
  credit_cost: number;
  duration_s: number | null;
  size_bytes: number | null;
  url: string | null; // same-origin path, e.g. /media/clips/...
  created_at: string;
  finished_at: string | null;
}

export const listClips = (matchId: string, signal?: AbortSignal) => call<Clip[]>(`/matches/${matchId}/clips`, { cache: "no-store", signal });

type ClipRequest = { kind: Clip["kind"]; steamid: string; round_number?: number; rounds?: number[]; all_kills?: boolean; weapon?: string; options?: ClipOptions };
type CrossMatchRequest = {
  kind: "montage";
  steamid: string;
  options: ClipOptions;
  sources: MontageSource[];
};

export const requestClip = (matchId: string, body: ClipRequest | (CrossMatchRequest & { quote: string })) =>
  jpost<Clip>(`/matches/${matchId}/clips`, body);

export const quoteMontage = (body: CrossMatchRequest) =>
  jpost<MontageQuote>(`/matches/${body.sources[0].match_id}/clips`, { ...body, preview: true });

/* ---------- notifications (spec §5.10) ---------- */
export type NotifKind = "analysis_done" | "highlight" | "video_ready" | "video_failed" | "team_invite" | "friend_request" | "demo_expiring" | "tournament_start" | "tournament_end" | "appeal_accepted" | "appeal_rejected" | "pro_ended" | "ticket_reply" | "new_login";
export interface Notif { id: number; kind: NotifKind; data: Record<string, string | number>; url: string; read: boolean; created_at: string }
export const getNotifications = (signal?: AbortSignal) => call<{ results: Notif[]; unread: number }>("/auth/notifications", { signal, cache: "no-store" });
export const markNotificationsRead = (body: { all: true } | { read: number[] }) =>
  call<{ unread: number }>("/auth/notifications", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const getNotifPrefs = () => call<{ kinds: Record<NotifKind, boolean> }>("/auth/notifications/prefs");
export const setNotifPrefs = (kinds: Partial<Record<NotifKind, boolean>>) =>
  call<{ kinds: Record<NotifKind, boolean> }>("/auth/notifications/prefs", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kinds }) });

/* ---------- desktop agent devices (spec §4.2) ---------- */
export interface DeviceDto { id: number; name: string; os: string; version: string; created_at: string; last_seen: string | null; health: { state?: string; cpu?: number; ram?: number; gpu?: number } }
export const listDevices = (signal?: AbortSignal) => call<{ results: DeviceDto[] }>("/auth/devices", { cache: "no-store", signal });
export const approveDevice = (code: string) =>
  call<{ name: string; os: string }>("/auth/device/approve", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code }) });
export const revokeDevice = (id: number) => call<null>(`/auth/devices/${id}`, { method: "DELETE" });

/* ---------- analytics & leaderboard (spec §5.4, §8.2) ---------- */
export interface Agg { matches: number; kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null;
  entry_success_pct: number | null; clutch_attempts: number; clutch_wins: number; utility_damage_per_round: number | null }
export interface SeriesPoint { match_id: number; map: string; at: string; result: "win" | "loss" | "draw" | null; kills: number; deaths: number; assists: number;
  kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null; verification: string }
export type Analytics = { available: false; reason: string } | {
  available: true; rating_formula: string; career: Agg; series: SeriesPoint[]; maps: (Agg & { map: string; win_rate: number | null })[];
  form: { last5: Agg; previous5: Agg | null };
};
export const getAnalytics = () => call<Analytics>("/analytics");
export interface BoardRow { rank: number; user: string; matches: number; kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; me: boolean }
export interface Leaderboard { min_matches: number; total: number; results: BoardRow[]; me: (Omit<BoardRow, "rank"> & { rank: number | null; excluded: { unverified: number; risk: number; flagged: number }; needs: number; public: boolean }) | null }
type LeaderboardPayload = Omit<Leaderboard, "total" | "me"> & {
  total?: number;
  me: (Omit<NonNullable<Leaderboard["me"]>, "rank"> & { rank?: number | null }) | null;
};
export async function getLeaderboard(limit = 25, offset = 0, signal?: AbortSignal): Promise<Leaderboard> {
  const data = await call<LeaderboardPayload>(
    `/leaderboard?limit=${encodeURIComponent(limit)}&offset=${encodeURIComponent(offset)}`, { signal, cache: "no-store" },
  );
  const total = data.total;
  const paged = typeof total === "number" && Number.isSafeInteger(total) && total >= 0;
  const rank = data.me?.rank === undefined ? data.results.find((row) => row.me)?.rank ?? null : data.me.rank;
  return {
    ...data,
    total: paged ? total : data.results.length,
    results: paged ? data.results : data.results.slice(offset, offset + limit),
    me: data.me ? { ...data.me, rank } : null,
  };
}

/* ---------- highlight library ---------- */
export interface LibraryHighlight { id: number; type: string; label: string; round: number; kills: number; match_id: number; map: string; at: string;
  feedback: string; clip_url: string | null; clip_seconds: number | null; clip_id: number | null }
export const getHighlightLibrary = () => call<{ results: LibraryHighlight[]; counts: Record<string, number> }>("/highlight-library", { cache: "no-store" });
export const setHighlightFeedback = (id: number, feedback: "correct" | "wrong" | "") =>
  call<unknown>(`/highlights/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ feedback }) });

/* ---------- public profile (spec §10.2) ---------- */
export interface PublicProfile {
  username: string; faceit_nickname: string | null; steam_id: string | null; joined: string;
  sections: { stats: boolean; matches: boolean; highlights: boolean };
  stats?: Agg | null; rating_formula?: string;
  matches?: { map: string; at: string; result: "win" | "loss" | "draw" | null; score: number[] | null; kills: number | null; deaths: number | null; assists: number | null; rating: number | null; verification: string }[];
  highlights?: { map: string; round: number; seconds: number | null; clip_url: string }[];
}
export const getPublicProfile = (username: string, signal?: AbortSignal) => call<PublicProfile>(`/players/${encodeURIComponent(username)}`, { signal });

/* ---------- teams & coach dashboard (spec §5.9) ---------- */
export type TeamRole = "owner" | "member" | "coach";
export interface TeamRow { id: number; name: string; tag: string; role: TeamRole; members: number }
export interface TeamDetail { id: number; name: string; tag: string; my_role: TeamRole; my_user_id: number; my_share_stats: boolean;
  roster: { user_id: number; name: string; username: string; role: TeamRole; joined_at: string; share_stats: boolean }[];
  invites?: { id: number; username: string; role: TeamRole }[] }
export interface TeamAnalytics { team: Agg | null; members: { user_id: number; name: string; role: TeamRole; shared: boolean; attention?: boolean;
  career?: Agg | null; last5?: Agg | null; previous5?: Agg | null }[] }
const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
/* ---------- friends ---------- */
export interface FriendsData {
  friends: { user_id: number; username: string; name: string; since: string }[];
  incoming: { id: number; user_id: number; username: string; name: string }[];
  outgoing: { id: number; user_id: number; username: string; name: string }[];
}
export const getFriends = (signal?: AbortSignal) => call<FriendsData>("/auth/friends", { signal, cache: "no-store" });
export const requestFriend = (username: string) => call<{ status: "sent" | "friends" }>("/auth/friends/request", json("POST", { username }));
export const answerFriend = (id: number, accept: boolean) => call<{ accepted: boolean }>(`/auth/friends/requests/${id}`, json("POST", { accept }));
export const removeFriend = (userId: number) => call<null>(`/auth/friends/${userId}`, { method: "DELETE" });
export interface BlockedUser { id: number; username: string; name: string }
export interface FriendActivity { id: number; username: string; name: string; map_name: string; played_at: string }
export interface FriendFeed { results: FriendActivity[]; next_before: number | null }
export const getBlockedUsers = (signal?: AbortSignal) => call<{ results: BlockedUser[] }>("/auth/friends/blocks", { signal, cache: "no-store" });
export type BlockTarget = { user_id: number } | { username: string };
export const blockUser = (target: BlockTarget) => call<BlockedUser>("/auth/friends/blocks", json("POST", target));
export const unblockUser = (userId: number) => call<null>(`/auth/friends/blocks/${userId}`, { method: "DELETE" });
export const getFriendFeed = (before: number | null, signal?: AbortSignal) =>
  call<FriendFeed>(`/auth/friends/feed${before === null ? "" : `?before=${encodeURIComponent(before)}`}`, { signal, cache: "no-store" });

/* ---------- developer API keys ---------- */
export interface ApiKeyRow { suspended?: boolean; id: number; name: string; prefix: string; scopes: string[]; created_at: string; last_used_at: string | null; use_count: number; revoked: boolean }
export const listApiKeys = () => call<{ results: ApiKeyRow[]; scopes: string[] }>("/auth/api-keys");
export const createApiKey = (name: string, scopes: string[]) => call<ApiKeyRow & { secret: string }>("/auth/api-keys", json("POST", { name, scopes }));
export const revokeApiKey = (id: number) => call<null>(`/auth/api-keys/${id}`, { method: "DELETE" });

export interface WebhookRow { suspended?: boolean; id: number; url: string; events: string[]; active: boolean; consecutive_failures: number; created_at: string }
export const listWebhooks = () => call<{ results: WebhookRow[]; events: string[] }>("/auth/webhooks");
export const createWebhook = (url: string, events: string[]) => call<WebhookRow & { secret: string }>("/auth/webhooks", json("POST", { url, events }));
export const deleteWebhook = (id: number) => call<null>(`/auth/webhooks/${id}`, { method: "DELETE" });
export const enableWebhook = (id: number) => call<WebhookRow>(`/auth/webhooks/${id}`, { method: "POST" });
export const testWebhook = (id: number) => call<{ ok: boolean; status_code: number | null; error: string }>(`/auth/webhooks/${id}/test`, { method: "POST" });

export interface Meter { used: number; limit: number; warn: boolean; full: boolean }
export interface StorageUsage {
  count: number;
  known_bytes: number;
  unknown_count: number;
  limit_bytes: number | null;
  warn: boolean;
  full: boolean;
}
export interface Entitlements { plan: "free" | "pro"; storage: Meter; storage_by_type?: Record<"raw" | "replay" | "mp4", StorageUsage>; api_keys: Meter; webhooks: Meter; ai_usd: Meter; credits: number; billing: string }
export const getEntitlements = (signal?: AbortSignal) => call<Entitlements>("/auth/entitlements", { signal });

export async function downloadMyData(): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_URL}/auth/me/export`, { headers: token ? { Authorization: `Token ${token}` } : {} });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const blob = await res.blob();
  if (!token || token !== getToken()) return;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = "demolens-export.json"; a.click();
  URL.revokeObjectURL(url);
}
export const deleteAccount = (username: string, password: string) =>
  call<{ demos_removed: number; demos_kept_for_others: number }>("/auth/me/delete", json("POST", { username, password }));

export const listTeams = (signal?: AbortSignal) => call<{ results: TeamRow[] }>("/auth/teams", { signal, cache: "no-store" });
export const createTeam = (name: string, tag: string) => call<TeamRow>("/auth/teams", json("POST", { name, tag }));
export const getTeam = (id: string, signal?: AbortSignal) => call<TeamDetail>(`/auth/teams/${id}`, { signal, cache: "no-store" });
export const disbandTeam = (id: number) => call<null>(`/auth/teams/${id}`, { method: "DELETE" });
export const inviteToTeam = (id: number, username: string, role: TeamRole) => call<{ id: number }>(`/auth/teams/${id}/invite`, json("POST", { username, role }));
export const cancelInvite = (id: number, inviteId: number) => call<null>(`/auth/teams/${id}/invites/${inviteId}`, { method: "DELETE" });
export const setMemberRole = (id: number, userId: number, role: TeamRole) => call<unknown>(`/auth/teams/${id}/members/${userId}`, json("PATCH", { role }));
export const setShareStats = (id: number, userId: number, share: boolean) => call<unknown>(`/auth/teams/${id}/members/${userId}`, json("PATCH", { share_stats: share }));
export const removeMember = (id: number, userId: number) => call<null>(`/auth/teams/${id}/members/${userId}`, { method: "DELETE" });
export const getTeamAnalytics = (id: string, signal?: AbortSignal) =>
  call<TeamAnalytics>(`/auth/teams/${id}/analytics`, { signal, cache: "no-store" });
export type CompareDays = 7 | 30 | 90;
export type CompareQuery =
  | { kind: "players"; left: number; right: number; days: CompareDays }
  | { kind: "teams"; right: number; days: CompareDays };
export type ComparisonSide = { id: number; name: string; matches: number; players: number;
  kd: number | null; adr: number | null; rating: number | null; kast_pct: number | null; hs_pct: number | null };
export type TeamComparisonResult = { kind: CompareQuery["kind"]; days: CompareDays; start: string; end: string; formula: string;
  left: ComparisonSide; right: ComparisonSide };
export function compareTeam(id: number, query: CompareQuery, signal?: AbortSignal) {
  const params = new URLSearchParams({ kind: query.kind, right: String(query.right), days: String(query.days) });
  if (query.kind === "players") params.set("left", String(query.left));
  return call<TeamComparisonResult>(`/auth/teams/${id}/compare?${params}`, { signal, cache: "no-store" });
}
export const myInvites = () => call<{ results: { id: number; team: string; role: TeamRole; from: string }[] }>("/auth/teams/invites");
export const answerInvite = (id: number, accept: boolean) => call<unknown>("/auth/teams/invites", json("POST", { id, accept }));

/* ---------- 2D replay & heatmaps ---------- */
export type ReplayEquipment = [balance: number | null, armor: number | null, weapon: string | null, utility: number | null, ammo: number | null];
export type ReplayEquipmentChange = [sampleIndex: number, value: ReplayEquipment | null];
export interface RoundPositions {
  step: number; tickrate: number; map: string; round: number; winner: string; bounds: [number, number, number, number] | null;
  t_players: string[]; ct_players: string[]; names: Record<string, string>; t: number[]; start_tick: number; end_tick?: number;
  p: Record<string, (number[] | null)[]>; // x, y, yaw, hp, then z and pitch when recorded
  equipment?: Record<string, ReplayEquipmentChange[]>;
  kills: { tick: number; attacker: string | null; victim: string; weapon: string; headshot: boolean }[];
  events: ReplayEvent[];
}
export interface ReplayEvent { tick: number; end: number | null; kind: "smoke" | "fire" | "flash" | "he" | "plant" | "defuse" | "explode"; x: number; y: number; steamid: string | null; site?: string | null }
export const getPositions = (matchId: string, round: number, signal?: AbortSignal) =>
  call<RoundPositions>(`/matches/${matchId}/positions?round=${round}`, { signal });
export interface UtilityPlayer { steamid: string; name: string; smokes: number; flashes: number; hes: number; fires: number; enemies_blinded: number | null;
  enemy_blind_s: number | null; team_blinded: number | null; team_blind_s: number | null; utility_damage: number; rounds: number; damage_per_round: number }
export interface UtilityData { players: UtilityPlayer[]; throws: { round: number; kind: "smoke" | "flash" | "he" | "fire"; x: number; y: number; steamid: string | null; tick: number }[]; map: string }
export const getUtility = (matchId: string, signal?: AbortSignal) => call<UtilityData>(`/matches/${matchId}/utility`, { signal });
export interface Heatmap { grid: number[][]; bounds: [number, number, number, number]; samples: number; map: string }
export const getHeatmap = (matchId: string, steamid: string, side: string, signal?: AbortSignal) =>
  call<Heatmap>(`/matches/${matchId}/heatmap?side=${side}${steamid ? `&steamid=${steamid}` : ""}`, { signal });

/* ---------- AI gateway: explanations and chat over the coach findings ---------- */
export interface AiMoney { spent_usd: number; budget_usd: number }
export const getAiUsage = () => call<AiMoney & { enabled: boolean; model: string }>("/ai/usage");
export const explainMatch = (matchId: string, lang: string, signal?: AbortSignal) =>
  call<{ text: string; cached: boolean; ungrounded?: string[] } & AiMoney>(`/ai/matches/${matchId}/explain`, { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ lang }) });
export interface ChatTurn { role: "user" | "assistant"; content: string }
export async function chatCoach(
  message: string, history: ChatTurn[], lang: string, signal: AbortSignal, onProgress: (characters: number) => void,
) {
  const response = await apiFetch("/ai/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, application/x-ndjson" },
    body: JSON.stringify({ message, history, lang, stream: true }),
    redirect: "error",
    signal,
  });
  if (!response.ok) await readJson<never>(response);
  return readChatReply(response, onProgress);
}

/* ---------- rule-based coach (spec §5.8) ---------- */
export interface Finding { id: string; kind: "issue" | "strength"; severity: number; confidence: "high" | "medium" | "low"; rounds: number[]; params: Record<string, number | string> }
export interface RoundCoachEvent {
  kind: "kill" | "death" | "assist";
  tick: number;
  seconds: number | null;
}
export interface RoundCoachAnalysis {
  round: number;
  events: RoundCoachEvent[];
  review: "early_death" | "multi_kill" | "review" | "insufficient";
}
export interface MatchCoach {
  player: string;
  rounds: number;
  has_utility: boolean;
  findings: Finding[];
  round_analysis?: RoundCoachAnalysis[];
}
export interface CareerCoach {
  completed_drills?: string[];
  analysed: number; enough_data: boolean; plan: { id: string; matches: number; of: number }[];
  issues: { id: string; matches: number; of: number; match_ids: number[] }[]; strengths: { id: string; matches: number; of: number; match_ids: number[] }[];
}
export const getMatchCoach = (matchId: string, signal?: AbortSignal) =>
  call<MatchCoach>(`/matches/${matchId}/coach`, { signal });
export const getCareerCoach = (signal?: AbortSignal) => call<CareerCoach>("/coach", { signal, cache: "no-store" });
export interface DrillProgress { id: string; completed: boolean }
export const saveDrillProgress = ({ id, completed }: DrillProgress, signal?: AbortSignal) =>
  call<DrillProgress>("/coach/progress", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id, completed }), signal,
  });

/* ---------- tournaments ---------- */
export type TournamentStatus = "open" | "running" | "finished" | "cancelled";
export type TournamentMode = "solo" | "team";
export type TournamentFormat = "single" | "double" | "groups";
export type TStageName = "group" | "playoff" | "main" | "winners" | "losers" | "final";
export interface TStage { stage: TStageName; group: number; rounds: { round: number; fixtures: TFixture[] }[] }
export interface TournamentBrief { id: number; name: string; mode?: TournamentMode; format: TournamentFormat; status: TournamentStatus; max_players: number; owner: string; players: number; champion: string | null; created_at: string }
export interface TFixture {
  id: number; slot: number; bye: boolean; void: boolean;
  a: { id: number; name: string } | null; b: { id: number; name: string } | null;
  winner: number | null;
  score_a?: number | null; score_b?: number | null;
  counter_a?: number | null; counter_b?: number | null;
  score_status?: "none" | "pending" | "disputed" | "final";
  my_side?: "a" | "b" | null; reported_by?: "a" | "b" | null;
}
export type FixtureScore = { score_a: number; score_b: number };
export interface TournamentDetail extends TournamentBrief {
  description: string; is_owner: boolean; joined: boolean;
  entries: { id: number; name: string; seed: number | null }[]; rounds: { round: number; fixtures: TFixture[] }[];
  stages: TStage[];
  standings: { group: number; rows: { id: number; name: string; wins: number; losses: number }[] }[];
}
export const listTournaments = (mine = false, signal?: AbortSignal) =>
  call<TournamentBrief[] | { results: TournamentBrief[]; modes: TournamentMode[] }>(
    `/tournaments?modes=1${mine ? "&mine=1" : ""}`, { signal, cache: "no-store" },
  );
export const getTournament = (id: string | number, signal?: AbortSignal) =>
  call<TournamentDetail>(`/tournaments/${id}`, { signal, cache: "no-store" });
export const createTournament = (name: string, max_players: number, description: string, format: TournamentFormat, teamId?: number) =>
  call<TournamentDetail>("/tournaments", json("POST", {
    name, max_players, description, format, ...(teamId === undefined ? {} : { mode: "team", team_id: teamId }),
  }));
export const joinTournament = (id: number, teamId?: number) =>
  call<TournamentDetail>(`/tournaments/${id}/join`, teamId === undefined ? { method: "POST" } : json("POST", { team_id: teamId }));
export const leaveTournament = (id: number) => call<TournamentDetail>(`/tournaments/${id}/join`, { method: "DELETE" });
export const startTournament = (id: number) => call<TournamentDetail>(`/tournaments/${id}/start`, { method: "POST" });
export const cancelTournament = (id: number) => call<TournamentDetail>(`/tournaments/${id}/cancel`, { method: "POST" });
export const reportResult = (id: number, fixtureId: number, winner: number) =>
  call<TournamentDetail>(`/tournaments/${id}/fixtures/${fixtureId}/result`, json("POST", { winner }));

export const reportScore = (id: number, fixtureId: number, score: FixtureScore, resolve = false) =>
  call<TournamentDetail>(`/tournaments/${id}/fixtures/${fixtureId}/result`, json("POST", {
    score_a: score.score_a, score_b: score.score_b, ...(resolve ? { resolve: true } : {}),
  }));

export const requestEmailVerification = () => call<{ verified: boolean; sent?: boolean }>("/auth/email/verify-request", { method: "POST" });
export const confirmEmail = (token: string) => call<{ verified: boolean }>("/auth/email/verify", json("POST", { token }));

/* ---------- Telegram ---------- */
export const telegramStatus = () => call<{ enabled: boolean; bot: string; linked: boolean }>("/auth/telegram/status");
export const telegramLink = () => call<{ url: string; expires_minutes: number }>("/auth/telegram/link", { method: "POST" });
export const telegramTest = () => call<{ sent: boolean }>("/auth/telegram/test", { method: "POST" });
export const telegramUnlink = () => call<{ linked: boolean }>("/auth/telegram/unlink", { method: "POST" });

/* ---------- integrity review and appeals ---------- */
export interface AppealDto { id: number; status: "open" | "accepted" | "rejected"; message: string; decision_note: string; created_at: string; decided_at: string | null }
export interface IntegrityDto { status: "ok" | "held" | "flagged"; can_appeal: boolean; appeals: AppealDto[] }
export const getIntegrity = (matchId: string | number) => call<IntegrityDto>(`/matches/${matchId}/integrity`);
export const openAppeal = (matchId: string | number, message: string) => call<AppealDto>(`/matches/${matchId}/appeal`, json("POST", { message }));
export interface ReviewMatchBrief { id: number; map: string; rounds: number; verification: string; risk_score: number; review_status: string; created_at: string; flags: { code: string; weight: number; detail: string }[] }
export interface ReviewQueue { threshold: number; appeals: (AppealDto & { user: string; match: ReviewMatchBrief })[]; unreviewed: ReviewMatchBrief[] }
export const getReviewQueue = () => call<ReviewQueue>("/staff/review");
export const decideAppeal = (id: number, decision: "accept" | "reject", note: string) => call<AppealDto>(`/staff/appeals/${id}/decide`, json("POST", { decision, note }));
export const reviewMatch = (id: number, status: "cleared" | "flagged", note: string) => call<{ review_status: string }>(`/staff/matches/${id}/review`, json("POST", { status, note }));

/* ---------- economy ---------- */
export type BuyType = "pistol" | "eco" | "force" | "full";
export interface EconSide { players: number; equip: number; bank: number; spent: number; start_money: number; type: BuyType }
export interface EconomyData {
  map: string; upsets: number[]; thresholds: { eco_below: number; full_from: number };
  rounds: { round: number; winner: string; T: EconSide; CT: EconSide }[];
  record: Record<"T" | "CT", Record<BuyType, { rounds: number; won: number }>>;
}
export const getEconomy = (matchId: string | number) => call<EconomyData>(`/matches/${matchId}/economy`);

/* ---------- billing / Pro ---------- */
export interface PlanLimits { api_keys: number; webhooks: number; ai_budget_x: number; storage_bytes: number }
export interface BillingState {
  operator_queue_tier?: "free" | "pro" | "team" | null;
  plan: "free" | "pro"; provider: string | null; plans: { free: PlanLimits; pro: PlanLimits };
  subscription: { active: boolean; period_end: string; source: string; cancel_at_period_end: boolean } | null;
  history: { id: number; kind: string; days: number; amount_minor: number; currency: string; note: string; created_at: string }[];
  sponsor?: BillingSponsor;
}
export const getBilling = (signal?: AbortSignal) => call<BillingState>("/billing", { signal });
export const redeemPromo = (code: string, signal?: AbortSignal) => call<BillingState>("/billing/promo", { ...json("POST", { code }), signal });
export const cancelPro = (signal?: AbortSignal) => call<BillingState>("/billing/cancel", { method: "POST", signal });
export const resumePro = (signal?: AbortSignal) => call<BillingState>("/billing/resume", { method: "POST", signal });

// ---- admin panel (staff only; each area needs its own scope)
export interface AdminUser { id: number; username: string; email: string; role: string; is_active: boolean; is_staff: boolean; date_joined: string; last_login: string | null; credits: number; steam_id: string | null; faceit: string | null; totp: boolean }
export interface AdminAudit { id: number; at: string; actor: string | null; action: string; match: number | null; target_user: string | null; detail: Record<string, unknown> }
export interface AdminUserDetail extends AdminUser { admin_scopes: string[]; subscription_end: string | null; matches: number; devices: number; audit: AdminAudit[] }
export interface AdminOverview {
  users: { total: number; new_7d: number; pro: number; suspended: number }; matches: { total: number; held_or_flagged: number };
  demos: { by_status: Record<string, number>; failed_24h: number; stuck_parsing: number }; clips: { by_status: Record<string, number>; failed_24h: number };
  storage: { demo_files: number; demo_bytes: number; clip_files: number; clip_bytes: number }; render_agent_last_seen: number | null; open_appeals: number;
}
export interface AdminProcessing {
  demos: { id: number; name: string; status: string; error: string; attempts: number; source: string; size_bytes: number; created_at: string; has_file: boolean }[];
  clips: { id: number; match: number; kind: string; status: string; attempts: number; agent: string; error: string; created_at: string; claimed_at: string | null }[];
  agents: { id: number; name: string; user: string; version: string; os: string; last_seen: string | null; health: Record<string, unknown> }[];
  render_agent_last_seen: number | null;
}
export const adminOverview = () => call<AdminOverview>("/admin/overview");
export const adminUsers = (q: string, suspended: boolean) => call<{ results: AdminUser[] }>(`/admin/users?q=${encodeURIComponent(q)}${suspended ? "&suspended=1" : ""}`);
export const adminUser = (id: number) => call<AdminUserDetail>(`/admin/users/${id}`);
export const adminUserAction = (id: number, body: Record<string, unknown>) => jpost<AdminUser>(`/admin/users/${id}/action`, body);
export const adminProcessing = () => call<AdminProcessing>("/admin/processing");
export const adminReprocess = (id: number, reason: string) => jpost<{ id: number }>(`/admin/demos/${id}/reprocess`, { reason });
export const adminAudit = (action: string, actor: string) => call<{ results: AdminAudit[] }>(`/admin/audit?action=${encodeURIComponent(action)}&actor=${encodeURIComponent(actor)}`);
export const adminFlags = () => call<{ flags: { key: string; description: string; enabled: boolean }[] }>("/admin/flags");
export const adminSetFlag = (key: string, enabled: boolean, reason: string) =>
  call<{ key: string }>("/admin/flags", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key, enabled, reason }) });

// ---- support tickets
export interface TicketMsg { id: number; from_staff: boolean; body: string; at: string; internal?: boolean; author?: string | null }
export interface Ticket { id: number; subject: string; category: string; status: "open" | "answered" | "closed"; match: number | null; created_at: string; updated_at: string; user?: string; user_id?: number; assignee?: string | null }
export interface TicketDetail extends Ticket { messages: TicketMsg[] }
export const myTickets = () => call<{ results: Ticket[]; categories: { value: string; label: string }[] }>("/support/tickets");
export const createTicket = (subject: string, category: string, body: string, match?: number) => jpost<TicketDetail>("/support/tickets", { subject, category, body, ...(match ? { match } : {}) });
export const myTicket = (id: number) => call<TicketDetail>(`/support/tickets/${id}`);
export const replyTicket = (id: number, body: string) => jpost<TicketDetail>(`/support/tickets/${id}`, { body });
export const closeTicket = (id: number) => jpost<TicketDetail>(`/support/tickets/${id}`, { close: true });
export const staffTickets = (status: string, q: string, mine: boolean) => call<{ results: Ticket[]; counts: Record<string, number> }>(`/admin/support?status=${status}&q=${encodeURIComponent(q)}${mine ? "&mine=1" : ""}`);
export const staffTicket = (id: number) => call<TicketDetail>(`/admin/support/${id}`);
export const staffTicketAct = (id: number, body: Record<string, unknown>) => jpost<TicketDetail>(`/admin/support/${id}`, body);

// ---- active sessions
export interface LoginSessionRow { id: number; browser: string; os: string; ip: string | null; created_at: string; last_seen: string | null; current: boolean; legacy: boolean }
export const getSessions = () => call<{ results: LoginSessionRow[] }>("/auth/sessions");
export const endSession = (id: number) => call<null>(`/auth/sessions/${id}`, { method: "DELETE" });
export const endOtherSessions = () => jpost<{ ended: number }>("/auth/sessions/revoke-others", {});

// ---- Google / Discord sign-in
export type OAuthProvider = "google" | "discord";
export const oauthProviders = () => call<Record<string, boolean>>("/auth/oauth/providers");
export async function oauthSignIn(provider: OAuthProvider, next: string) {
  const { url } = await jpost<{ url: string }>(`/auth/oauth/${provider}/start`, { next });
  window.location.assign(url);
}
export const oauthUnlink = (provider: OAuthProvider) => jpost<Me>(`/auth/oauth/${provider}/unlink`, {});

// ---- API key usage
export interface KeyUsage { days: number; total: number; errors: number; rate_limited: number; per_day: { day: string; calls: number; errors: number }[]; per_endpoint: { endpoint: string; calls: number; errors: number }[] }
export const getKeyUsage = (id: number) => call<KeyUsage>(`/auth/api-keys/${id}/usage`);

export const undoResult = (id: number, fixtureId: number) => call<TournamentDetail>(`/tournaments/${id}/fixtures/${fixtureId}/result`, { method: "DELETE" });
export const clearScoreReports = (id: number, fixtureId: number) =>
  call<TournamentDetail>(`/tournaments/${id}/fixtures/${fixtureId}/result?reports=1`, { method: "DELETE" });

// ---- DemoLens as an OAuth provider
export interface ConsentInfo { app: string; developer: string; scopes: string[]; redirect_host: string }
export interface OAuthAppRow { id: number; name: string; client_id: string; redirect_uris: string[]; confidential: boolean; disabled: boolean; created_at: string; client_secret?: string | null }
export interface ConnectedApp { app_id: number; name: string; developer: string; scopes: string[]; since: string; last_used_at: string | null }
export const getConsent = (query: string) => call<ConsentInfo>(`/auth/authorize?${query}`);
export const answerConsent = (params: Record<string, string>, approve: boolean) => jpost<{ redirect: string }>("/auth/authorize", { ...params, approve });
export const listApps = () => call<{ results: OAuthAppRow[] }>("/auth/apps");
export const createApp = (name: string, redirect_uris: string[], confidential: boolean) => jpost<OAuthAppRow>("/auth/apps", { name, redirect_uris, confidential });
export const editApp = (id: number, name: string, redirect_uris: string[]) =>
  call<OAuthAppRow>(`/auth/apps/${id}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, redirect_uris }),
  });
export const rotateAppSecret = (id: number) => jpost<OAuthAppRow>(`/auth/apps/${id}/rotate-secret`, {});
export const deleteApp = (id: number) => call<null>(`/auth/apps/${id}`, { method: "DELETE" });
export const listConnectedApps = () => call<{ results: ConnectedApp[] }>("/auth/connected-apps");
export const disconnectApp = (appId: number) => call<null>(`/auth/connected-apps/${appId}`, { method: "DELETE" });

export interface WeaponVideo { id: number; status: "queued" | "rendering" | "ready"; url: string | null; options?: Partial<ClipOptions> }
export interface WeaponMatch { match_id: number; map: string; at: string; kills: number; can_record: boolean; video: WeaponVideo | null;
  rounds: { round: number; kills: number; headshots: number; video: WeaponVideo | null }[] }
export const getWeaponKills = (weapon: string) =>
  call<{ weapons: Record<string, number>; steamid: string; matches: WeaponMatch[] }>(`/weapon-kills?weapon=${encodeURIComponent(weapon)}`, { cache: "no-store" });
