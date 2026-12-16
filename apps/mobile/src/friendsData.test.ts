import assert from "node:assert/strict";
import { test } from "node:test";
import type { Api } from "./api.ts";
import { blockPlayer, FriendsReader, readFriends, unblockPlayer } from "./friendsData.ts";

const relationships = {
  friends: [{ user_id: 1, username: "visible", name: "Visible" }, { user_id: 2, username: "blocked", name: "Blocked" }],
  incoming: [], outgoing: [],
};
const blocked = [{ id: 2, username: "blocked", name: "Blocked" }];
const event = { id: 8, name: "Visible", username: "visible", map_name: "de_nuke", played_at: "2026-12-16T10:00:00Z" };
const fakeApi = (respond: (path: string, body?: unknown, method?: string, signal?: AbortSignal) => unknown) => ({
  call: async <T>(path: string, body?: unknown, method?: string, signal?: AbortSignal) => await respond(path, body, method, signal) as T,
}) satisfies Pick<Api, "call">;

test("friend activity uses the cursor and only keeps friend, map and time details", async () => {
  const signal = new AbortController().signal;
  const seen: string[] = [];
  const api = fakeApi((path, _, method, actualSignal) => {
    seen.push(path);
    assert.equal(method, "GET");
    assert.equal(actualSignal, signal);
    if (path.endsWith("/blocks")) return { results: blocked };
    if (path.includes("/feed")) return { results: [{ ...event, demo_url: "private" },
      { ...event, id: 7, username: "blocked" }, { ...event, id: 6, username: "nonfriend" }], next_before: 5 };
    return relationships;
  });
  const result = await readFriends(api, 9, signal);
  assert.deepEqual(seen, ["/auth/friends", "/auth/friends/blocks", "/auth/friends/feed?before=9"]);
  assert.deepEqual(result.feed, { results: [event], next_before: 5 });
  assert.deepEqual(result.blocked, blocked);
});

test("block uses exact trimmed username and unblock uses the blocked user's id", async () => {
  const signal = new AbortController().signal;
  const seen: unknown[][] = [];
  const api = fakeApi((...args) => { seen.push(args); });
  await blockPlayer(api, "  player.one  ", signal);
  const selected = { user_id: 22, username: "old-name" };
  await blockPlayer(api, selected, signal);
  await unblockPlayer(api, 22, signal);
  assert.deepEqual(seen, [
    ["/auth/friends/blocks", { username: "player.one" }, "POST", signal],
    ["/auth/friends/blocks", { user_id: 22 }, "POST", signal],
    ["/auth/friends/blocks/22", undefined, "DELETE", signal],
  ]);
});

test("a delayed pre-mutation feed cannot replace the refreshed data or report an old error", async () => {
  const reader = new FriendsReader();
  const cursors: (number | undefined)[] = [];
  let release!: (value: unknown) => void;
  let oldSignal: AbortSignal | undefined;
  const oldFeed = new Promise((resolve) => { release = resolve; });
  const api = fakeApi((path, _, __, signal) => {
    if (path.endsWith("/blocks")) return { results: [] };
    if (path.endsWith("?before=35")) {
      oldSignal = signal;
      return oldFeed;
    }
    if (path.endsWith("/feed")) return { results: [], next_before: null };
    return relationships;
  });
  const record = (data: { before?: number }) => cursors.push(data.before);
  const unexpectedError = () => assert.fail("stale error shown");
  const oldRequest = reader.read(api, 35, record, unexpectedError);
  reader.invalidate(); // Begin a relationship mutation.
  assert.equal(oldSignal?.aborted, true);
  await reader.read(api, undefined, record, unexpectedError);
  release(null); // Simulate an obsolete response that ignores abort and fails decoding.
  await oldRequest;
  assert.deepEqual(cursors, [undefined]);
});

test("friend and block management work independently of activity availability", async () => {
  const paths: string[] = [];
  const api = fakeApi((path) => {
    paths.push(path);
    if (path.endsWith("/feed")) throw new Error("offline");
    return path.endsWith("/blocks") ? { results: blocked } : relationships;
  });
  const signal = new AbortController().signal;
  assert.deepEqual(await readFriends(api, undefined, signal, "friends"), { relationships });
  assert.deepEqual(await readFriends(api, undefined, signal, "blocked"), { blocked });
  assert.deepEqual(paths, ["/auth/friends", "/auth/friends/blocks"]);
});
