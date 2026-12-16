import type { Api } from "./api.ts";

export type Playback = { url: string; format?: unknown; matchId?: number; clipId?: number };

export function createPlaybackSession(
  api: Pick<Api, "base" | "clips">,
  { url, format, matchId, clipId }: Playback,
) {
  return async (signal: AbortSignal) => {
    if (matchId === undefined || clipId === undefined) return { uri: new URL(url, api.base).toString(), format };

    const clip = (await api.clips(matchId, signal)).find(({ id }) => id === clipId);
    return {
      uri: clip?.url ? new URL(clip.url, api.base).toString() : "",
      format: clip?.options?.format ?? format,
    };
  };
}
