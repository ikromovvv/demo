const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flush } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { API_URL, getBlockedUsers, blockUser, unblockUser, getFriendFeed } = require("../lib/api.ts");
const helpers = require("../lib/friend-feed.ts");
const { watchFriendSession } = require("../lib/friend-session.ts");

test("blocking, unblocking and paginating activity use their authenticated API routes", async (t) => {
  const signal = new AbortController().signal;
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ results: [], next_before: null }));
  await getBlockedUsers(signal);
  await blockUser({ username: "Exact.Player" });
  await blockUser({ user_id: 47 });
  await unblockUser(13);
  await getFriendFeed(null, signal);
  await getFriendFeed(24, signal);
  assert.deepEqual(fetch.mock.calls.map(({ arguments: [url, options] }) => [
    url, options.method ?? "GET", options.body && JSON.parse(options.body), options.signal
  ]), [
    [`${API_URL}/auth/friends/blocks`, "GET", undefined, signal],
    [`${API_URL}/auth/friends/blocks`, "POST", { username: "Exact.Player" }, undefined],
    [`${API_URL}/auth/friends/blocks`, "POST", { user_id: 47 }, undefined],
    [`${API_URL}/auth/friends/blocks/13`, "DELETE", undefined, undefined],
    [`${API_URL}/auth/friends/feed`, "GET", undefined, signal],
    [`${API_URL}/auth/friends/feed?before=24`, "GET", undefined, signal],
  ]);
  assert.deepEqual(fetch.mock.calls.filter(({ arguments: [, options] }) => !options.method)
    .map(({ arguments: [, options] }) => options.cache), ["no-store", "no-store", "no-store"]);
});

test("activity retains server order, deduplicates rows and stops on a repeated cursor", () => {
  const item = (id) => ({ id, name: "Friend", username: "friend", map_name: "de_mirage", played_at: "2026-12-01T00:00:00Z" });
  const first = helpers.appendFriendFeed([], { results: [item(9), item(7)], next_before: 7 }, null);
  const second = helpers.appendFriendFeed(first.results, { results: [item(7), item(3)], next_before: 3 }, 7);
  assert.deepEqual(second.results.map(({ id }) => id), [9, 7, 3]);
  assert.equal(second.next_before, 3);
  assert.equal(helpers.appendFriendFeed(second.results, { results: [], next_before: 3 }, 3).next_before, null);
});

test("unmounted friend activity discards a late page and never creates a match or profile link", async () => {
  const source = readFileSync(require.resolve("../components/FriendActivity.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const evaluate = compileFunction(outputText, ["require", "exports"]);
  const exports = {};
  const state = [];
  const refs = [];
  const requests = [];
  let slot, ref, effect;
  let token = "first-account";
  evaluate((id) => {
    if (id === "react") return {
      useCallback: (fn) => fn, useEffect: (fn) => { effect = fn; },
      useRef: (initial) => refs[ref++] ??= { current: initial },
      useState: (initial) => {
        const index = slot++;
        if (!(index in state)) state[index] = initial;
        return [state[index], (value) => { state[index] = typeof value === "function" ? value(state[index]) : value; }];
      },
    };
    if (id === "lucide-react") return { Map: "i" };
    if (id === "@/lib/data") return { mapLabel: (map) => map };
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang: "en", t: (key, args) => `${key} ${args?.map ?? ""}`.trim() }) };
    if (id === "@/lib/RegionalContext") return { useRegionalFormats: () => ({ date: (value) => new Date(value).toISOString() }) };
    if (id === "@/lib/friend-feed") return helpers;
    if (id === "@/lib/api") return {
      getFriendFeed: (before, signal) => new Promise((resolve) => requests.push({ before, signal, resolve })),
    };
    return require(id);
  }, exports);
  const render = () => { slot = 0; ref = 0; return exports.FriendActivity({ isCurrent: () => token === "first-account" }); };
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  render();
  const initial = effect();
  initial();
  const dispose = effect();
  assert.equal(requests[0].signal.aborted, true);
  requests[0].resolve({ results: [{ id: 3, username: "stale", name: "Stale", map_name: "de_ancient" }], next_before: null });
  requests[1].resolve({ results: [{ id: 4, username: "fresh", name: "Fresh", map_name: "de_mirage", played_at: "2026-12-01T00:00:00Z" }], next_before: 4 });
  await flush();
  const rendered = nodes(render());
  assert.equal(rendered.filter((entry) => entry.type === "li").length, 1);
  assert.ok(rendered.some((entry) => Children.toArray(entry.props.children).join("") === "@fresh"));
  assert.ok(!rendered.some((entry) => Children.toArray(entry.props.children).join("") === "@stale"));
  assert.equal(rendered.some((entry) => entry.props.href), false);
  rendered.find((entry) => entry.type === "button").props.onClick();
  assert.equal(requests.at(-1).before, 4);
  const older = requests.at(-1);
  token = "different-account";
  older.resolve({ results: [{ id: 2, username: "prior-account", name: "Prior account", map_name: "de_nuke" }], next_before: null });
  await flush();
  assert.ok(!nodes(render()).some((entry) => Children.toArray(entry.props.children).join("") === "@prior-account"));
  // The old "load more" event is inert before the actual parent unmount too.
  rendered.find((entry) => entry.type === "button").props.onClick();
  assert.equal(requests.length, 3);
  dispose();
});

test("a token switch immediately invalidates old actions and increments the mount revision", () => {
  let token = "session-one";
  const snapshots = [];
  const watcher = watchFriendSession(() => token, (snapshot) => snapshots.push(snapshot));
  watcher.sync();
  const first = snapshots[0];
  assert.equal(first.isCurrent(), true);
  token = "session-two";
  assert.equal(first.isCurrent(), false);
  watcher.sync();
  const second = snapshots[1];
  assert.equal(second.revision, first.revision + 1);
  assert.equal(second.isCurrent(), true);
  token = "session-one";
  watcher.sync();
  assert.equal(first.isCurrent(), false);
  assert.equal(second.isCurrent(), false);
  assert.equal(snapshots[2].isCurrent(), true);
  watcher.dispose();
  assert.equal(snapshots[2].isCurrent(), false);
});

test("blocking from a stale display name targets the original account ID and refuses a cross-session confirmation", async () => {
  const source = readFileSync(require.resolve("../app/(app)/friends/page.tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  });
  const evaluate = compileFunction(outputText + "\nexports.FriendsSession = FriendsSession;", ["require", "exports"]);
  const exports = {};
  const state = [];
  const refs = [];
  const blocked = [];
  let stateSlot, refSlot, effects;
  let current = true;
  const prior = { user_id: 7, username: "before-rename", name: "Friend", since: "" };
  evaluate((id) => {
    if (id === "react") return {
      useRef: (initial) => refs[refSlot++] ??= { current: initial },
      useEffect: (fn) => effects.push(fn),
      useState: (initial) => {
        const index = stateSlot++;
        if (!(index in state)) state[index] = initial;
        return [state[index], (value) => { state[index] = typeof value === "function" ? value(state[index]) : value; }];
      },
    };
    if (id === "next/link") return { default: "a" };
    if (id === "lucide-react") return { Shield: "i" };
    if (id === "@/components/FriendActivity") return { FriendActivity: "div", friendActionClass: "button" };
    if (id === "@/lib/i18n") return { useT: () => (key) => key };
    if (id === "@/lib/friend-session") return { watchFriendSession };
    if (id === "@/lib/api") return {
      getFriends: async () => ({ friends: [prior], incoming: [], outgoing: [] }),
      getBlockedUsers: async () => ({ results: [] }),
      blockUser: async (identity) => { blocked.push(identity); return { id: 7, username: "after-rename", name: "Friend" }; },
    };
    return require(id);
  }, exports);

  const isCurrent = () => current;
  const render = () => { stateSlot = 0; refSlot = 0; effects = []; return exports.FriendsSession({ isCurrent }); };
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  render();
  effects[0]();
  await flush();
  nodes(render()).find((node) => node.props["aria-label"] === "fr.blockConfirm").props.onClick();
  const confirmation = nodes(render()).find((node) => node.props["aria-labelledby"] === "block-confirmation-heading");
  const submit = nodes(confirmation).find((node) => node.props.children === "fr.block").props.onClick;
  current = false;
  submit();
  assert.deepEqual(blocked, []);
  current = true;
  submit();
  await flush();
  assert.deepEqual(blocked, [{ user_id: prior.user_id }]);
});
