import type { Api } from "./api.ts";

export type Telegram = { enabled: boolean; linked: boolean; bot: string };
type Match = { faceit_match_id: string; match_id: number | null; map: string; finished_at: number;
  import_state: "importing" | "failed" | null; score: [number, number] | null };
export type History = { linked: boolean; results: Match[]; error?: string };

export const telegramStatus = (api: Api) => api.call<Telegram>("/auth/telegram/status");
export const telegramUnlink = (api: Api) => api.call("/auth/telegram/unlink", {});
export async function telegramURL(api: Api, bot: string) {
  const { url } = await api.call<{ url: string }>("/auth/telegram/link", {});
  if (!/^[a-zA-Z0-9_]+$/.test(bot) || !/^https:\/\/t\.me\/[a-zA-Z0-9_]+\?start=[a-zA-Z0-9_-]+$/.test(url)
      || !url.startsWith(`https://t.me/${bot}?start=`)) throw new Error("Unexpected bot address");
  return url;
}
export const history = (api: Api) => api.call<History>("/faceit/matches");
export async function importMatch(api: Api, id: string) {
  if (!/^[a-zA-Z0-9_-]{1,100}$/.test(id)) throw new Error("Invalid FACEIT match ID");
  return api.call<{ state: "done" | "importing" }>(`/faceit/matches/${id}/import`, {});
}
