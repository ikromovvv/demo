import type { Api, Friends } from "./api.ts";

type FriendApi = Pick<Api, "call">;
export type BlockedPlayer = { id: number; username: string; name: string };
export type FriendActivity = BlockedPlayer & { map_name: string; played_at: string };
type FeedPage = { results: FriendActivity[]; next_before: number | null };
export type FriendsSection = "friends" | "activity" | "blocked";
export type FriendsSnapshot = { relationships?: Friends; blocked?: BlockedPlayer[]; feed?: FeedPage; before?: number };

const path = "/auth/friends";

export function blockPlayer(api: FriendApi, target: string | { user_id: number }, signal?: AbortSignal) {
  const body = typeof target === "string" ? { username: target.trim() } : { user_id: target.user_id };
  return api.call(path + "/blocks", body, "POST", signal);
}

export function unblockPlayer(api: FriendApi, id: number, signal?: AbortSignal) {
  return api.call(path + `/blocks/${id}`, undefined, "DELETE", signal);
}

export async function readFriends(api: FriendApi, before: number | undefined, signal: AbortSignal, section: FriendsSection = "activity"): Promise<FriendsSnapshot> {
  if (section === "friends") return { relationships: await api.call<Friends>(path, undefined, "GET", signal) };
  if (section === "blocked") {
    const { results } = await api.call<{ results: BlockedPlayer[] }>(path + "/blocks", undefined, "GET", signal);
    return { blocked: results };
  }
  const query = before === undefined ? "" : `?before=${before}`;
  const [relationships, blocks, activity] = await Promise.all([
    api.call<Friends>(path, undefined, "GET", signal),
    api.call<{ results: BlockedPlayer[] }>(path + "/blocks", undefined, "GET", signal),
    api.call<FeedPage>(path + "/feed" + query, undefined, "GET", signal),
  ]);
  const friends = new Set(relationships.friends.map(({ username }) => username));
  const blocked = new Set(blocks.results.map(({ username }) => username));
  const results = activity.results
    .filter(({ username }) => friends.has(username) && !blocked.has(username))
    .map(({ id, username, name, map_name, played_at }) => ({ id, username, name, map_name, played_at }));
  return { relationships, blocked: blocks.results, feed: { results, next_before: activity.next_before }, before };
}

/** A refresh or mutation can invalidate an arriving page even if the transport ignores abort. */
export class FriendsReader {
  private pending?: AbortController;

  invalidate() {
    this.pending?.abort();
    this.pending = undefined;
  }

  async read(api: FriendApi, before: number | undefined, onData: (data: FriendsSnapshot) => void, onError: () => void, section: FriendsSection = "activity") {
    this.invalidate();
    const request = new AbortController();
    this.pending = request;
    try {
      const data = await readFriends(api, before, request.signal, section);
      if (!request.signal.aborted) onData(data);
    } catch {
      if (!request.signal.aborted) onError();
    } finally {
      if (this.pending === request) this.pending = undefined;
    }
  }
}
