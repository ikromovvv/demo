const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { setImmediate: flush } = require("node:timers/promises");
const { compileFunction } = require("node:vm");
const { Children, isValidElement } = require("react");
const ts = require("typescript");
const { API_URL, getLeaderboard } = require("../lib/api.ts");
const helpers = require("../lib/leaderboard.ts");

test("leaderboard retrieves a bounded page with an abort signal and private cache policy", async (t) => {
  const signal = new AbortController().signal;
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ total: 0, results: [], me: null }));
  await getLeaderboard();
  await getLeaderboard(25, 50, signal);
  const calls = fetch.mock.calls.map(({ arguments: [url, options] }) => [url, options.cache, options.signal]);
  assert.deepEqual(calls, [
    [`${API_URL}/leaderboard?limit=25&offset=0`, "no-store", undefined],
    [`${API_URL}/leaderboard?limit=25&offset=50`, "no-store", signal],
  ]);
});

test("rank offsets preserve server ranks, with unranked and zero metrics distinct", () => {
  assert.equal(helpers.positionOffset(null), null);
  assert.equal(helpers.positionOffset(0), null);
  assert.equal(helpers.positionOffset(1), 0);
  assert.equal(helpers.positionOffset(25), 0);
  assert.equal(helpers.positionOffset(26), 25);
  assert.equal(helpers.positionOffset(151), 150);
  assert.equal(helpers.lastLeaderboardOffset(0), 0);
  assert.equal(helpers.lastLeaderboardOffset(50), 25);
  assert.equal(helpers.leaderboardValue(null, "en"), null);
  assert.equal(helpers.leaderboardValue(0, "en"), "0.00");
  assert.equal(helpers.leaderboardValue(78.5, "en", 1, true), "78.5%");
});

const source = readFileSync(require.resolve("../app/(app)/leaderboard/page.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const evaluate = compileFunction(outputText + "\nexports.LeaderboardSession = LeaderboardSession;", ["require", "exports"]);

function leaderboardView() {
  const state = [], refs = [], requests = [], exports = {};
  let i, j, effects, previous, foreground = 0, current = true;
  evaluate((id) => {
    if (id === "react") return {
      useRef: (initial) => refs[j++] ??= { current: initial },
      useEffect: (fn, deps) => effects.push({ fn, deps }),
      useState: (initial) => {
        const slot = i++;
        if (!(slot in state)) state[slot] = initial;
        return [state[slot], (value) => { state[slot] = typeof value === "function" ? value(state[slot]) : value; }];
      },
    };
    if (id === "next/link") return { default: "a" };
    if (id === "lucide-react") return { ChevronLeft: "i", ChevronRight: "i", LocateFixed: "i", Trophy: "i" };
    if (id === "@/lib/i18n") return { useI18n: () => ({ lang: "en", t: (key) => key }) };
    if (id === "@/lib/friend-session") return {};
    if (id === "@/lib/leaderboard") return helpers;
    if (id === "@/lib/api") return {
      getLeaderboard: (limit, offset, signal) => new Promise((resolve, reject) => requests.push({ limit, offset, signal, resolve, reject })),
    };
    return require(id);
  }, exports);
  const isCurrent = () => current;
  function render() {
    i = 0; j = 0; effects = [];
    const result = exports.LeaderboardSession({ isCurrent, foregroundRevision: foreground });
    const effect = effects[0];
    if (!previous || effect.deps.some((dep, index) => dep !== previous.deps[index])) {
      previous?.cleanup?.();
      previous = { deps: effect.deps, cleanup: effect.fn() };
    }
    return nodes(result);
  }
  function nodes(node) {
    return isValidElement(node) ? [node, ...Children.toArray(node.props.children).flatMap(nodes)] : [];
  }
  function click(label) {
    const control = render().find((node) => node.type === "button" && Children.toArray(node.props.children).includes(label));
    assert.ok(control && !control.props.disabled, label);
    control.props.onClick();
    return render();
  }
  render();
  return { requests, render, click, foreground: () => { foreground++; return render(); }, expire: () => { current = false; return render(); } };
}

const row = (rank, user, me = false) => ({ rank, user, me, matches: 5, rating: 1.09, adr: null, kd: 0, kast_pct: 69.4 });
const mine = { ...row(78, "Mine", true), public: false, needs: 0, excluded: { unverified: 0, risk: 0, flagged: 0 } };
const response = (results, total = 92) => ({ min_matches: 3, total, results, me: mine });
const names = (elements) => elements.filter((node) => node.props.scope === "row").map((node) => Children.toArray(node.props.children)[0]);

test("rapid navigation and foreground reload ignore stale pages and clear prior account results", async () => {
  const view = leaderboardView();
  view.requests[0].resolve(response([row(1, "First page")]));
  await flush();
  assert.deepEqual(names(view.render()), ["First page"]);
  assert.deepEqual(names(view.click("lb.jump")), []);
  assert.equal(view.requests[1].offset, 75);
  view.click("lb.prev");
  assert.equal(view.requests[1].signal.aborted, true);
  assert.equal(view.requests[2].offset, 50);
  view.requests[1].resolve(response([mine]));
  view.requests[2].resolve(response([row(51, "Selected page")]));
  await flush();
  assert.deepEqual(names(view.render()), ["Selected page"]);

  assert.deepEqual(names(view.foreground()), []);
  assert.equal(view.requests[3].offset, 50);
  view.expire();
  view.requests[3].resolve(response([row(51, "Prior account")]));
  await flush();
  assert.deepEqual(names(view.render()), []);
});

test("a vanished page redirects to the current last page and a transient error can be retried", async () => {
  const view = leaderboardView();
  view.requests[0].resolve(response([row(1, "First page")]));
  await flush();
  view.click("lb.jump");
  view.requests[1].resolve(response([], 23));
  await flush();
  view.render();
  assert.equal(view.requests[2].offset, 0);
  view.requests[2].reject(Object.assign(new Error("network"), { status: 503 }));
  await flush();
  assert.ok(view.render().some((node) => node.props.role === "alert" && node.props.children === "lb.failed"));
  view.click("lb.retry");
  view.requests[3].reject(Object.assign(new Error("expired"), { status: 401 }));
  await flush();
  assert.ok(view.render().some((node) => typeof node.type === "function" && node.type.name === "SignInNotice"));
});

test("legacy full-board responses are sliced and preserve the viewer’s out-of-page rank", async (t) => {
  const allRows = Array.from({ length: 32 }, (_, i) => row(i + 1, `Player ${i + 1}`, i === 30));
  const legacyMe = { ...mine };
  delete legacyMe.rank;
  t.mock.method(globalThis, "fetch", async () => Response.json({ min_matches: 3, results: allRows, me: legacyMe }));
  const firstPage = await getLeaderboard();
  assert.equal(firstPage.total, 32);
  assert.equal(firstPage.me.rank, 31);
  assert.equal(firstPage.results.length, 25);
  assert.equal(firstPage.results.some(({ me }) => me), false);
  const secondPage = await getLeaderboard(25, 25);
  assert.equal(secondPage.results.length, 7);
  assert.equal(secondPage.results[0].rank, 26);
  assert.deepEqual(secondPage.results.find(({ me }) => me), allRows[30]);
});

test("visibility and focus events coalesce to one foreground refresh", () => {
  const pending = new Map();
  let nextId = 0, refreshes = 0;
  const refresh = helpers.coalesceLeaderboardRefresh(() => refreshes++,
    (run) => { pending.set(++nextId, run); return nextId; },
    (id) => pending.delete(id));
  refresh.request();
  refresh.request();
  assert.equal(pending.size, 1);
  const [[frame, run]] = pending;
  pending.delete(frame);
  run();
  assert.equal(refreshes, 1);
  refresh.request();
  assert.equal(pending.size, 1);
  refresh.dispose();
  assert.equal(pending.size, 0);
});
