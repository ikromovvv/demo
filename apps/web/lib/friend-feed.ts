import type { FriendActivity, FriendFeed } from "./api";

export function appendFriendFeed(existing: FriendActivity[], page: FriendFeed, cursor: number | null): FriendFeed {
  const entries = new Map(existing.map((row) => [row.id, row]));
  for (const row of page.results) entries.set(row.id, row);
  const next = page.next_before;
  return {
    results: [...entries.values()],
    next_before: next !== null && Number.isSafeInteger(next) && next > 0 && (cursor === null || next < cursor) ? next : null,
  };
}
