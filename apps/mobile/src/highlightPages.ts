import type { Highlight } from "./api.ts";
import { isNewClip } from "./logic.ts";

export const HIGHLIGHTS_PER_PAGE = 12;

export type HighlightVideo = Highlight & { clip_id: number; clip_url: string };
export type VideoGroup = [HighlightVideo, ...HighlightVideo[]];

function hasVideo(highlight: Highlight): highlight is HighlightVideo {
  return !!highlight.clip_id && !!highlight.clip_url;
}

export function groupHighlightVideos(highlights: readonly Highlight[]): VideoGroup[] {
  const byClip = new Map<number, VideoGroup>();
  for (const highlight of highlights) {
    if (!hasVideo(highlight)) continue;
    const group = byClip.get(highlight.clip_id);
    if (group) group.push(highlight);
    else byClip.set(highlight.clip_id, [highlight]);
  }
  return [...byClip.values()];
}

export function orderHighlightVideos(groups: readonly VideoGroup[], seen: ReadonlySet<number>, now: number): VideoGroup[] {
  const fresh = (h: HighlightVideo) => Number(isNewClip(h.clip_id, h.clip_ready_at, seen, now));
  return [...groups].sort(([a], [b]) => fresh(b) - fresh(a) || (b.clip_ready_at ?? "").localeCompare(a.clip_ready_at ?? ""));
}

export function highlightPage<T>(items: readonly T[], requested: number) {
  const pages = Math.max(1, Math.ceil(items.length / HIGHLIGHTS_PER_PAGE));
  const page = Math.min(Math.max(1, requested), pages);
  const start = (page - 1) * HIGHLIGHTS_PER_PAGE;
  return { page, pages, items: items.slice(start, start + HIGHLIGHTS_PER_PAGE) };
}

export interface HighlightPagePin {
  active: number;
  clip: number;
  keys: number[];
}

export function pinnedHighlights<T>(
  items: readonly T[], pin: HighlightPagePin | null,
  keyOf: (item: T) => number, clipOf: (item: T) => number | null,
): T[] | null {
  if (!pin) return null;
  const latest = new Map(items.map((item) => [keyOf(item), item]));
  const active = latest.get(pin.active);
  if (active === undefined || clipOf(active) !== pin.clip) return null;
  return pin.keys.flatMap((key) => {
    const item = latest.get(key);
    return item === undefined ? [] : [item];
  });
}
