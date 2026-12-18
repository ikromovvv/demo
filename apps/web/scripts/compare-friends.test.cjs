const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");

const source = readFileSync(require.resolve("../app/(app)/compare/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const evaluate = compileFunction(`${outputText}\nObject.assign(exports, { ComparisonTabs, OpponentPicker, FaceitComparison });`, ["require", "exports"]);
const providerSource = readFileSync(require.resolve("../app/(app)/compare/ProviderFriends.tsx"), "utf8");
const evaluateProvider = compileFunction(ts.transpileModule(providerSource, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
}).outputText, ["require", "exports"]);
const flush = () => new Promise(setImmediate);
const friend = (user_id, username, name) => ({ user_id, username, name, since: "" });

function mount(name, api) {
  const states = [], refs = [], exports = {};
  let stateIndex, refIndex, effects;
  const load = name === "ProviderFriends" ? evaluateProvider : evaluate;
  load((id) => {
    if (id === "react") return {
      useCallback: (callback) => callback,
      useEffect: (effect) => effects.push(effect),
      useId: () => "opponent-picker",
      useRef: (current) => refs[refIndex++] ??= { current },
      useState: (initial) => {
        const index = stateIndex++;
        if (!(index in states)) states[index] = initial;
        return [states[index], (value) => { states[index] = typeof value === "function" ? value(states[index]) : value; }];
      },
    };
    if (id === "next/link") return { default: "a" };
    if (id === "lucide-react") return { ArrowUpRight: "i", Search: "i", Users: "i" };
    if (id === "@/lib/api") return api;
    if (id === "@/lib/i18n") return { useI18n: () => ({ t: (key) => key, lang: "en" }), useT: () => (key) => key };
    if (id === "@/lib/RegionalContext") return { useRegionalFormats: () => ({ number: String }) };
    if (id === "./ProviderFriends") return { ProviderFriends: "div" };
    if (id === "@/components/AppShell" || id === "@/lib/data" || id === "@/lib/regional") return {};
    if (id === "@/lib/match-comparison") return require("../lib/match-comparison.ts");
    if (id === "@/lib/player-navigation") return require("../lib/player-navigation.ts");
    return require(id);
  }, exports);
  return {
    render(props) {
      stateIndex = refIndex = 0;
      effects = [];
      return exports[name](props);
    },
    effect(index) { return effects[index](); },
  };
}

function nodes(node) {
  return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
}

test("accepted friends load once for both modes and a replaced session cannot publish the list", async () => {
  let token = "first-account";
  const pending = [];
  const component = mount("ComparisonTabs", {
    getToken: () => token,
    getFriends: (signal) => new Promise((resolve) => pending.push({ signal, resolve })),
  });
  const props = { linked: true, nickname: "Mine", accountReady: true };
  component.render(props);
  component.effect(0);
  component.render(props);
  const dispose = component.effect(1);
  const accepted = [friend(1, "friend", "Friend")];
  pending[0].resolve({ friends: accepted, incoming: [friend(2, "pending", "Pending")] });
  await flush();
  let rendered = nodes(component.render(props));
  const faceit = rendered.find((entry) => entry.type.name === "FaceitComparison");
  assert.equal(faceit.props.friends, accepted);
  faceit.props.onSteamFriend("CanonicalUser");
  rendered = nodes(component.render(props));
  const career = rendered.find((entry) => entry.type.name === "CareerComparison");
  assert.equal(career.props.friends, accepted);
  assert.equal(career.props.steamTarget.username, "CanonicalUser");
  assert.equal(pending.length, 1);
  career.props.retryFriends();
  dispose();
  component.render(props);
  const disposeRetry = component.effect(1);
  token = "new-account";
  pending[1].resolve({ friends: [friend(3, "stale", "Stale")] });
  await flush();
  assert.equal(career.props.isCurrent(), false);
  assert.equal(nodes(component.render(props)).some((entry) => entry.type.name === "CareerComparison"), false);
  disposeRetry();
  assert.equal(pending[1].signal.aborted, true);
});

test("the inline list shows accepted friends, searches names and ignores an old-session click", () => {
  const clicked = [];
  let current = true;
  const component = mount("OpponentPicker", {});
  const props = { friends: [friend(1, "one", "Alpha"), friend(2, "two", "Beta")], isCurrent: () => current,
    onFriend: (username) => clicked.push(username) };
  let rendered = nodes(component.render(props));
  assert.equal(rendered.filter((entry) => entry.type === "li").length, 2);
  assert.ok(!rendered.some((entry) => entry.type === "dialog"));
  rendered.find((entry) => entry.type === "input").props.onChange({ target: { value: "bet" } });
  rendered = nodes(component.render(props));
  const row = rendered.find((entry) => entry.type === "li");
  assert.equal(rendered.filter((entry) => entry.type === "li").length, 1);
  row.props.children.props.onClick();
  current = false;
  row.props.children.props.onClick();
  assert.deepEqual(clicked, ["two"]);
  assert.equal(component.render(props), null);
  current = true;
  const empty = nodes(component.render({ ...props, friends: [] }));
  assert.ok(empty.some((entry) => entry.props.role === "status" && entry.props.children === "fr.none"));
  assert.ok(empty.some((entry) => entry.props.href === "/friends"));
});

test("a stale friend lookup cannot replace a later choice or start a provider request", async () => {
  const profiles = [], comparisons = [];
  const component = mount("FaceitComparison", {
    getToken: () => "local-token",
    getPublicProfile: (username, signal) => new Promise((resolve, reject) => profiles.push({ username, signal, resolve, reject })),
    call: (path, options) => new Promise((resolve) => comparisons.push({ path, signal: options.signal, resolve })),
  });
  const props = { fallbackName: "Mine", isCurrent: () => true };
  const picker = () => nodes(component.render(props)).find((entry) => entry.type.name === "OpponentPicker");
  picker();
  const dispose = component.effect(0);
  picker().props.onFriend("first");
  picker().props.onFriend("latest");
  assert.equal(comparisons[0].signal.aborted, true);
  assert.equal(profiles[0].signal.aborted, true);
  profiles[1].resolve({ faceit_nickname: "Latest FACEIT" });
  profiles[0].resolve({ faceit_nickname: "Stale FACEIT" });
  await flush();
  assert.deepEqual(comparisons.map((request) => request.path), ["/faceit/compare?nickname=", "/faceit/compare?nickname=Latest%20FACEIT"]);
  comparisons[1].resolve({ left: { name: "Mine" }, right: { name: "Latest FACEIT" } });
  comparisons[0].resolve({ left: { name: "Old result" }, right: null });
  await flush();
  const selection = nodes(component.render(props)).find((entry) => entry.type.name === "SelectionHeader");
  assert.equal(selection.props.right.name, "Latest FACEIT");
  picker().props.onFriend("private");
  profiles[2].reject({ status: 404 });
  await flush();
  assert.equal(comparisons.length, 2);
  assert.ok(nodes(component.render(props)).some((entry) => entry.props.role === "alert"));
  dispose();
});

test("provider friends load on expansion and use only the current page and session", async () => {
  const pending = [], picked = [];
  let current = true;
  const component = mount("ProviderFriends", {
    call: (path, options) => new Promise((resolve) => pending.push({ path, options, resolve })),
  });
  const props = { provider: "faceit", onCompare: (nickname) => picked.push(nickname), isCurrent: () => current };
  const wrapper = component.render(props);
  component.effect(0);
  assert.equal(pending.length, 0);
  wrapper.props.onToggle({ currentTarget: { open: true } });
  component.render(props);
  const dispose = component.effect(0);
  assert.equal(pending[0].path, "/auth/friends/providers/faceit?offset=0");
  assert.equal(pending[0].options.cache, "no-store");
  pending[0].resolve({ provider: "faceit", state: "ready", next_offset: 8, previous_offset: null,
    results: [{ id: "known-id", name: "VerifiedFriend", profile_url: "https://www.faceit.com/en/players/VerifiedFriend", can_compare: true }] });
  await flush();
  const visible = nodes(component.render(props));
  assert.ok(visible.some((entry) => entry.props.href === "https://www.faceit.com/en/players/VerifiedFriend"));
  const compare = visible.find((entry) => entry.type === "button" && entry.props.children === "cmp.run");
  compare.props.onClick();
  visible.find((entry) => entry.type === "button" && entry.props.children === "lb.next").props.onClick();
  dispose();
  component.render(props);
  const disposeNext = component.effect(0);
  assert.equal(pending[1].path, "/auth/friends/providers/faceit?offset=8");
  current = false;
  pending[1].resolve({ provider: "faceit", state: "private", results: [] });
  compare.props.onClick();
  await flush();
  assert.deepEqual(picked, ["VerifiedFriend"]);
  assert.equal(component.render(props), null);
  disposeNext();
});

test("Steam friend rows can resolve FACEIT without a local Career and keep the profile link separate", async () => {
  const picked = [], faceit = [];
  const component = mount("ProviderFriends", {
    call: async () => ({ provider: "steam", state: "ready", next_offset: null, previous_offset: null, results: [
      { id: "provider-one", name: "Steam Name", compare_username: "CanonicalUser", can_compare: true, profile_url: "https://steamcommunity.com/profiles/provider-one" },
      { id: "provider-two", name: "Second Name", can_compare: false, profile_url: "https://steamcommunity.com/profiles/provider-two" },
    ] }),
  });
  const props = { provider: "steam", onCompare: (username) => picked.push(username),
    onFaceitCompare: (steamId) => faceit.push(steamId), isCurrent: () => true };
  component.render(props).props.onToggle({ currentTarget: { open: true } });
  component.render(props);
  const dispose = component.effect(0);
  await flush();
  const rendered = nodes(component.render(props));
  const buttons = rendered.filter((entry) => entry.type === "button");
  assert.equal(buttons.length, 3);
  buttons.find((entry) => entry.props.children === "an.career").props.onClick();
  buttons.find((entry) => entry.props["aria-label"] === "cmp.run · FACEIT · Second Name").props.onClick();
  assert.ok(rendered.some((entry) => entry.props.href === "https://steamcommunity.com/profiles/provider-two"));
  assert.deepEqual(picked, ["CanonicalUser"]);
  assert.deepEqual(faceit, ["provider-two"]);
  dispose();
});

test("a Steam selection renders the exact lookup result and reports an explicit miss", async () => {
  const calls = [];
  let state = "unavailable";
  const component = mount("FaceitComparison", {
    getToken: () => "local-token",
    call: async (path, options) => {
      calls.push([path, options.method, JSON.parse(options.body)]);
      return state === "ready" ? { state, left: { name: "Owner" }, right: { name: "VerifiedNickname" } } : { state };
    },
  });
  const props = { fallbackName: "Mine", isCurrent: () => true, steamTarget: { steamId: "76561198001000002" } };
  const picker = () => nodes(component.render(props)).find((entry) => entry.type.name === "OpponentPicker");
  picker();
  const dispose = component.effect(0);
  component.effect(1);
  await flush();
  const first = ["/auth/friends/providers/steam/faceit", "POST", { steam_id: "76561198001000002" }];
  assert.deepEqual(calls, [first]);
  const failed = nodes(component.render(props));
  state = "ready";
  failed.find((entry) => entry.props.children === "cmp.retry").props.onClick();
  await flush();
  const ready = nodes(component.render(props));
  assert.deepEqual(calls, [first, first]);
  assert.equal(ready.find((entry) => entry.type.name === "SelectionHeader").props.right.name, "VerifiedNickname");
  state = "absent";
  picker().props.onSteamFaceit("76561198001000003");
  await flush();
  const missing = nodes(component.render(props));
  assert.deepEqual(calls.at(-1), ["/auth/friends/providers/steam/faceit", "POST", { steam_id: "76561198001000003" }]);
  assert.ok(missing.some((entry) => entry.props.role === "alert" && entry.props.children === "No FACEIT CS2 stats were found for this Steam friend."));
  assert.equal(missing.find((entry) => entry.type.name === "SelectionHeader").props.right.name, "cmp.rightPlayer");
  dispose();
});
