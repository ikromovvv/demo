import type { Api } from "./api.ts";

export type Playback = { url: string; format?: unknown; poster?: string | null; matchId?: number; clipId?: number };

export async function resolvePlayback(api: Pick<Api, "base" | "clips">, clip: Playback, signal: AbortSignal) {
  const hasIdentity = clip.matchId !== undefined && clip.clipId !== undefined;
  const latest = hasIdentity
    ? (await api.clips(clip.matchId!, signal)).find(({ id }) => id === clip.clipId)
    : undefined;
  const path = hasIdentity ? latest?.url : clip.url;
  const poster = hasIdentity ? latest?.poster : clip.poster;
  return {
    uri: path ? new URL(path, api.base).toString() : "",
    format: latest?.options?.format ?? clip.format,
    poster: poster ? new URL(poster, api.base).toString() : null,
  };
}
