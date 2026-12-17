export interface ClipSession {
  token: string;
  wake: () => void;
}

export function isClipSessionCurrent(
  session: ClipSession | null,
  active: ClipSession | null,
  token: string | null,
): session is ClipSession {
  return session !== null && session === active && session.token === token;
}

export async function queueMissingClips(
  rounds: number[],
  current: () => boolean,
  needsClip: (round: number) => boolean,
  submit: (round: number) => Promise<string | null>,
): Promise<string | null> {
  for (const round of rounds) {
    if (!current()) return null;
    if (!needsClip(round)) continue;
    const error = await submit(round);
    if (!current()) return null;
    if (error) return error;
  }
  return null;
}

export function renderRequestErrorKey(error: unknown) {
  if (!(error instanceof Error) || !("code" in error)) return undefined;
  if (error.code === "mp4_storage_full") return "clip.mp4StorageFull";
  if (error.code === "mp4_storage_unknown") return "clip.mp4StorageUnknown";
  if (error.code === "operator_capacity_unavailable") return "clip.capacityUnavailable";
  if (error.code === "logo_mark_unavailable") return "mark.agent";
  if (error.code === "branding_unavailable") return "brand.agent";
  if (error.code === "hud_palette_unavailable") return "hud.paletteAgent";
  if (error.code === "hud_lang_unavailable") return "hud.agent";
  return undefined;
}

export function renderStoredErrorKey(error: string | undefined) {
  if (error === "MP4 storage limit exceeded.") return "clip.mp4StorageFull";
  if (error === "MP4 storage usage is unknown.") return "clip.mp4StorageUnknown";
  return undefined;
}
